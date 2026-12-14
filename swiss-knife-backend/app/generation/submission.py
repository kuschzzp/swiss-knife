"""生成任务提交用例：幂等检查、选路、额度预留及参考图持久化。

任务插入和额度预留共享一个数据库事务。文件系统不支持数据库事务，
因此明确失败时补偿删除新文件；提交结果不确定时保留文件供孤儿清理处理。
"""

import logging
from pathlib import Path
from time import monotonic
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.logging import log_event
from app.generation.contracts import JobInput, JobRejected
from app.generation.quota import lock_generation_user, quota_today, reserve_quota
from app.generation.routing import route_model
from app.media.files import (
    MAX_REFERENCE_BYTES,
    MAX_REFERENCES,
    markup_path,
    mask_path,
    reference_path,
    write_private_file,
)
from app.persistence.database import utc_now
from app.persistence.models import Job, User

LOGGER = logging.getLogger(__name__)


def existing_request(db: Session, user: User, submitted: JobInput) -> Job | None:
    """在用户范围内核对 request_id 及完整输入指纹；同编号不同参数必须拒绝。"""
    previous = db.scalar(
        select(Job).where(
            Job.user_id == user.id,
            Job.request_id == submitted.request_id,
            Job.deleted_at.is_(None),
        )
    )
    if previous is None:
        return None

    expected = (
        submitted.model_id,
        submitted.prompt,
        submitted.size,
        submitted.count,
        submitted.reference_digest,
        submitted.quality,
        submitted.background,
        submitted.output_format,
        submitted.output_compression,
        submitted.complexity,
        submitted.moderation,
        submitted.input_fidelity,
        submitted.mask.digest if submitted.mask is not None else "",
        submitted.markup.digest if submitted.markup is not None else "",
    )
    actual = (
        previous.model_id,
        previous.prompt,
        previous.size,
        previous.count,
        previous.reference_digest,
        previous.quality,
        previous.background,
        previous.output_format,
        previous.output_compression,
        previous.complexity,
        previous.moderation,
        previous.input_fidelity,
        previous.mask_digest,
        previous.markup_digest,
    )
    if previous.expires_at and previous.expires_at <= utc_now():
        raise JobRejected("这次请求的记录已过期，请重新提交。", 409)
    if expected != actual:
        raise JobRejected("请求编号已被其他生成任务使用。", 409)
    return previous


def _submit_job(db: Session, user: User, submitted: JobInput, media_root: Path) -> tuple[Job, bool]:
    """预留额度、插入任务并保存参考图，返回任务以及本次是否首次创建。

    唯一约束是并发重试的最终防线；遇到冲突先回滚，再查找已成功写入的
    原请求。数据库 COMMIT 响应丢失时不能认定写入失败或删除可能已关联的图。"""
    references = submitted.all_references
    if len(references) > MAX_REFERENCES:
        raise JobRejected(f"最多添加 {MAX_REFERENCES} 张参考图。")
    if sum(len(image.data) for image in references) > MAX_REFERENCE_BYTES:
        raise JobRejected("参考图总大小不能超过 100 MB。")
    user = lock_generation_user(db, user)
    previous = existing_request(db, user, submitted)
    if previous:
        return previous, False

    stored_references = []
    try:
        model = route_model(db, submitted)

        quota_date = quota_today()
        job_id = uuid4()
        credits = 0
        if not user.is_superuser:
            credits = reserve_quota(db, user, quota_date, submitted.count, job_id)
        job = Job(
            id=job_id,
            user_id=user.id,
            channel_id=model.channel_id,
            channel_name=model.channel.name,
            request_id=submitted.request_id,
            model_id=submitted.model_id,
            model_name=model.name,
            upstream_model=model.upstream_model,
            prompt=submitted.prompt,
            size=submitted.size,
            count=submitted.count,
            quality=submitted.quality,
            background=submitted.background,
            output_format=submitted.output_format,
            output_compression=submitted.output_compression,
            complexity=submitted.complexity,
            moderation=submitted.moderation,
            input_fidelity=submitted.input_fidelity,
            reference_digest=submitted.reference_digest,
            reference_extension=references[0].extension if references else "",
            reference_images=[
                {"extension": image.extension, "digest": image.digest} for image in references
            ],
            mask_extension=submitted.mask.extension if submitted.mask is not None else "",
            mask_digest=submitted.mask.digest if submitted.mask is not None else "",
            markup_extension=submitted.markup.extension if submitted.markup is not None else "",
            markup_digest=submitted.markup.digest if submitted.markup is not None else "",
            quota_date=quota_date,
            quota_exempt=user.is_superuser,
            credit_reserved=credits,
        )
        db.add(job)
        db.flush()
        for position, image in enumerate(references):
            path = reference_path(media_root, job, position)
            stored_references.append(path)
            write_private_file(path, image.data)
        for image, path_for in (
            (submitted.mask, mask_path),
            (submitted.markup, markup_path),
        ):
            if image is not None:
                path = path_for(media_root, job)
                stored_references.append(path)
                write_private_file(path, image.data)
        db.commit()
    except (IntegrityError, JobRejected):
        db.rollback()
        for path in stored_references:
            path.unlink(missing_ok=True)
        previous = existing_request(db, user, submitted)
        if previous:
            return previous, False
        raise
    except DBAPIError:
        # COMMIT 响应丢失时任务可能已提交；保留参考图，由孤儿清理回收真正无主文件。
        db.rollback()
        raise
    except Exception:
        db.rollback()
        for path in stored_references:
            path.unlink(missing_ok=True)
        raise
    return job, True


def submit_job(db: Session, user: User, submitted: JobInput, media_root: Path) -> tuple[Job, bool]:
    """记录提交结果及幂等命中，不记录提示词、参考图内容或文件名。

    在进入事务前采集纯标识，避免回滚后为写日志重新加载已过期的 ORM 对象。
    请求上下文中的 request_id 由 HTTP 日志层补齐，submission_id 是业务幂等编号。
    """
    started = monotonic()
    fields = {
        "user_id": str(user.id),
        "submission_id": str(submitted.request_id),
        "model_id": str(submitted.model_id),
        "requested_count": submitted.count,
        "reference_count": len(submitted.all_references),
    }
    try:
        job, created = _submit_job(db, user, submitted, media_root)
    except JobRejected as exc:
        log_event(
            LOGGER,
            logging.WARNING,
            "job.submit_rejected",
            "生成任务提交被拒绝",
            **fields,
            status=exc.status,
            reason="submission_rejected",
            duration_ms=round((monotonic() - started) * 1000, 2),
        )
        raise
    except Exception:
        log_event(
            LOGGER,
            logging.ERROR,
            "job.submit_failed",
            "生成任务提交异常",
            exc_info=True,
            **fields,
            reason="submission_error",
            duration_ms=round((monotonic() - started) * 1000, 2),
        )
        raise
    log_event(
        LOGGER,
        logging.INFO,
        "job.queued" if created else "job.reused",
        "生成任务已进入队列" if created else "复用已有生成任务，未重复预留额度",
        **fields,
        job_id=str(job.id),
        channel_id=str(job.channel_id),
        model=job.upstream_model,
        duration_ms=round((monotonic() - started) * 1000, 2),
    )
    return job, created
