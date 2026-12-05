"""用户主动重试失败任务：复制原参数和参考图，创建独立且可幂等提交的新任务。"""

import hashlib
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.generation.contracts import JobInput, JobRejected
from app.generation.queries import available_models, visible_jobs
from app.generation.quota import settle_quota
from app.generation.submission import submit_job
from app.media.files import (
    MAX_REFERENCES,
    TYPES_BY_EXTENSION,
    UploadedReference,
    markup_path,
    mask_path,
    read_reference,
    reference_metadata,
    reference_path,
)
from app.persistence.models import ImageModel, Job, User


def _fingerprint(job: Job) -> tuple:
    """模型 ID 可随渠道重建改变，重试幂等比较实际上游模型和完整输入快照。"""
    return (
        job.upstream_model,
        job.prompt,
        job.size,
        job.count,
        job.reference_digest,
        job.quality,
        job.background,
        job.output_format,
        job.output_compression,
        job.complexity,
        job.moderation,
        job.input_fidelity,
        job.mask_digest,
        job.markup_digest,
    )


def _stored_png(path: Path, digest: str) -> UploadedReference:
    """重新读取已校验的遮罩/标记图，并核对摘要，避免文件被替换后继续复用。"""
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Checksum mismatch")
    return UploadedReference(data, "png", digest)


def _extras(media_root: Path, source: Job):
    """读取遮罩与标记图；缺失或摘要不符时要求用户重新提交。"""
    try:
        mask = (
            _stored_png(mask_path(media_root, source), source.mask_digest)
            if source.mask_extension
            else None
        )
        markup = (
            _stored_png(markup_path(media_root, source), source.markup_digest)
            if source.markup_extension
            else None
        )
    except (OSError, ValueError):
        raise JobRejected("原遮罩图或标记图已不可用，请重新提交后生成。", 409) from None
    return mask, markup


def _references(media_root: Path, source: Job):
    """重新验证保留的参考图并按原顺序读取；旧版本已清理的图片要求用户补传。"""
    metadata = reference_metadata(source)
    if len(metadata) > MAX_REFERENCES:
        raise JobRejected("原参考图已不可用，请重新上传参考图后生成。", 409)
    references = []
    try:
        for position, item in enumerate(metadata):
            if item["extension"] not in TYPES_BY_EXTENSION:
                raise ValueError("Invalid reference extension")
            with reference_path(media_root, source, position).open("rb") as handle:
                image = read_reference(SimpleNamespace(file=handle, size=None))
            if image.extension != item["extension"] or image.digest != item["digest"]:
                raise ValueError("Reference checksum mismatch")
            references.append(image)
    except (OSError, ValueError, KeyError, TypeError):
        raise JobRejected("原参考图已不可用，请重新上传全部参考图后生成。", 409) from None
    return tuple(references)


def retry_job(
    db: Session, user: User, job_id: UUID, request_id: UUID, media_root: Path
) -> tuple[Job, bool]:
    """权限、原任务终态、幂等与额度均在服务端校验；不覆盖失败记录或自动重发。"""
    source = db.scalar(visible_jobs(user).where(Job.id == job_id).with_for_update())
    if source is None:
        raise JobRejected("生成记录不存在或已过期。", 404)
    if source.status not in {Job.Status.FAILED, Job.Status.UNCERTAIN}:
        raise JobRejected("仅生成失败的任务可以重新生成。", 409)
    if request_id == source.request_id:
        raise JobRejected("重新生成需要使用新的请求编号。", 409)

    previous = db.scalar(
        select(Job).where(
            Job.user_id == user.id,
            Job.request_id == request_id,
            Job.deleted_at.is_(None),
        )
    )
    if previous is not None:
        if _fingerprint(previous) != _fingerprint(source):
            raise JobRejected("请求编号已被其他生成任务使用。", 409)
        # 响应丢失后再次点击返回同一新任务，不复制图片、不再次预留额度。
        return previous, False

    requested = db.get(ImageModel, source.model_id)
    if requested is None or requested.upstream_model != source.upstream_model:
        requested = db.scalar(
            available_models()
            .where(ImageModel.upstream_model == source.upstream_model)
            .order_by(ImageModel.id)
            .limit(1)
        )
    if requested is None:
        raise JobRejected("原模型目前不可用，请选择模型后重新生成。")
    references = _references(media_root, source)
    mask, markup = _extras(media_root, source)
    if source.status == Job.Status.UNCERTAIN:
        # 兼容旧数据；持有任务锁，和超时回收并发时也只归还一次旧预留。
        settle_quota(db, source, 0)
        source.status = Job.Status.FAILED
        source.error = "生成失败，请点击重新生成。"
    return submit_job(
        db,
        user,
        JobInput(
            request_id=request_id,
            model_id=requested.id,
            prompt=source.prompt,
            size=source.size,
            count=source.count,
            quality=source.quality,
            background=source.background,
            output_format=source.output_format,
            output_compression=source.output_compression,
            complexity=source.complexity,
            moderation=source.moderation,
            input_fidelity=source.input_fidelity,
            references=references,
            mask=mask,
            markup=markup,
        ),
        media_root,
    )
