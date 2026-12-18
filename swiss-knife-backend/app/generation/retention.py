"""任务媒体的保留期清理与超时任务回收。

只处理 ``media/jobs``，不会遍历长期保存的模板示例图或个人素材目录。
时间由 Worker 显式传入，避免调度与清理各自采样导致换日或测试边界不一致。
"""

import logging
import shutil
from datetime import timedelta
from itertools import batched
from uuid import UUID

from sqlalchemy import and_, delete, or_, select

from app.core.logging import log_event
from app.core.system_config import image_retention
from app.core.timeouts import DEFAULT_JOB_TIMEOUT_SECONDS, DEFAULT_QUEUE_TIMEOUT_SECONDS
from app.generation.quota import prepare_settlements, settle_quota
from app.media.files import job_directory
from app.persistence.models import Job

LOGGER = logging.getLogger(__name__)
ORPHAN_AFTER = timedelta(hours=1)
FAILED_MESSAGE = "生成失败，未收到可用图片，请点击“重新生成”再次尝试。"


def remove_file(path) -> None:
    """尽力删除私有图片；清理失败留待后续回收，不掩盖原始生成错误。"""
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        log_event(
            LOGGER,
            logging.ERROR,
            "cleanup.file_failed",
            "无法删除任务图片，将在后续清理中重试",
            exc_info=True,
            errno=exc.errno,
        )


def clean_stale_jobs(
    factory,
    media_root,
    now,
    *,
    timeout_seconds=DEFAULT_JOB_TIMEOUT_SECONDS,
    queue_timeout_seconds=DEFAULT_QUEUE_TIMEOUT_SECONDS,
):
    """加锁回收排队和执行超时，Web 与 Worker 可并发调用且只结算一次。

    排队、执行超时以及旧版 uncertain 统一失败并归还预留额度；旧终态在同一
    行锁内转换，重复检查不会二次退款。失败参考图保留至任务到期供用户重试。
    """
    running_cutoff = now - timedelta(seconds=timeout_seconds)
    queue_cutoff = now - timedelta(seconds=queue_timeout_seconds)
    with factory.begin() as db:
        jobs = list(
            db.scalars(
                select(Job)
                .where(
                    or_(
                        Job.status == Job.Status.UNCERTAIN,
                        and_(
                            Job.status == Job.Status.RUNNING,
                            or_(
                                Job.started_at <= running_cutoff,
                                and_(Job.started_at.is_(None), Job.created_at <= running_cutoff),
                            ),
                        ),
                        and_(Job.status == Job.Status.QUEUED, Job.created_at <= queue_cutoff),
                    )
                )
                .order_by(Job.created_at, Job.id)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        )
        prepare_settlements(db, jobs)
        for job in jobs:
            previous_status = job.status
            settle_quota(db, job, 0)
            if job.status == Job.Status.QUEUED:
                job.error = "排队等待超时，任务尚未调用上游，已释放额度。请检查 Worker 后重新生成。"
            elif job.status == Job.Status.UNCERTAIN:
                job.error = FAILED_MESSAGE
            else:
                job.error = "生成超时，未收到图片，已释放额度。请点击“重新生成”再次尝试。"
            job.status = Job.Status.FAILED
            # 旧终态不重新延长保留期，新结束任务则从本次回收时间开始计算。
            job.finished_at = job.finished_at if previous_status == Job.Status.UNCERTAIN else now
            job.finished_at = job.finished_at or now
            job.expires_at = job.expires_at if previous_status == Job.Status.UNCERTAIN else None
            job.expires_at = job.expires_at or job.finished_at + image_retention(db)

    for job in jobs:
        log_event(
            LOGGER,
            logging.WARNING,
            "cleanup.stale_job",
            "已回收超时任务，不会自动重新调用上游",
            job_id=str(job.id),
            status=job.status,
            quota_settlement="released",
        )


def remove_directory(path):
    """幂等删除任务目录；只有确认删除成功后才允许删掉对应数据库记录。"""
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return True
    except OSError as exc:
        log_event(
            LOGGER,
            logging.ERROR,
            "cleanup.directory_failed",
            "无法删除任务媒体目录，保留数据库引用",
            exc_info=True,
            errno=exc.errno,
        )
        return False
    return True


def clean_expired_jobs(db, media_root, now):
    """分批删除到期任务，先确认媒体删除成功再删除元数据，避免遗留无人管理的文件。"""
    expired = list(
        db.scalars(
            select(Job.id).where(Job.expires_at <= now).limit(500).with_for_update(skip_locked=True)
        )
    )
    removed = [job_id for job_id in expired if remove_directory(job_directory(media_root, job_id))]
    if removed:
        db.execute(delete(Job).where(Job.id.in_(removed), Job.expires_at <= now))
        # 调用方尚未提交事务，因此明确区分已完成的媒体删除与暂存的数据库删除。
        log_event(
            LOGGER,
            logging.INFO,
            "cleanup.expired_jobs_staged",
            "到期任务媒体已回收，数据库删除等待事务提交",
            removed_count=len(removed),
            phase="staged",
        )


def expired_directories(root, cutoff):
    """只枚举足够旧且名称为规范 UUID 的真实目录，跳过符号链接与仍在写入的新目录。"""
    for path in root.iterdir():
        try:
            job_id = UUID(path.name)
            if path.name != str(job_id) or path.is_symlink() or not path.is_dir():
                continue
            if path.stat().st_mtime >= cutoff:
                continue
        except (FileNotFoundError, ValueError):
            continue
        yield job_id, path


def clean_orphan_directories(db, media_root, now):
    """分批查询任务目录是否仍有元数据引用，只回收超过宽限期的无主目录。"""
    root = media_root / "jobs"
    if not root.is_dir():
        return
    cutoff = (now - ORPHAN_AFTER).timestamp()
    for group in batched(expired_directories(root, cutoff), 250):
        existing = set(
            db.scalars(select(Job.id).where(Job.id.in_([job_id for job_id, _ in group])))
        )
        for job_id, path in group:
            if job_id not in existing and remove_directory(path):
                log_event(
                    LOGGER,
                    logging.INFO,
                    "cleanup.orphan_removed",
                    "已回收无数据库引用的任务媒体目录",
                    job_id=str(job_id),
                )
