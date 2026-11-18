"""任务媒体的保留期清理与不确定任务回收。

只处理 ``media/jobs``，不会遍历长期保存的模板示例图或个人素材目录。
时间由 Worker 显式传入，避免调度与清理各自采样导致换日或测试边界不一致。
"""

import logging
import shutil
from datetime import timedelta
from itertools import batched
from uuid import UUID

from sqlalchemy import delete, select

from app.generation.constants import RETENTION
from app.media.files import job_directory, reference_paths
from app.persistence.models import Job

LOGGER = logging.getLogger(__name__)
STALE_AFTER = timedelta(minutes=10)
ORPHAN_AFTER = timedelta(hours=1)
UNCERTAIN_MESSAGE = "生成结果暂无法确认。为避免重复计费，系统不会自动重试。"


def remove_file(path) -> None:
    """尽力删除私有图片；清理失败留待后续回收，不掩盖原始生成错误。"""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        LOGGER.exception("Unable to remove private image %s", path)


def clean_stale_jobs(factory, media_root, now):
    """将长时间运行任务标记结果不确定，再删除临时参考图；不重新调用付费上游。"""
    with factory.begin() as db:
        jobs = list(
            db.scalars(
                select(Job)
                .where(Job.status == Job.Status.RUNNING, Job.started_at < now - STALE_AFTER)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        )
        for job in jobs:
            job.status = Job.Status.UNCERTAIN
            job.error = UNCERTAIN_MESSAGE
            job.finished_at = now
            job.expires_at = now + RETENTION

    for job in jobs:
        for path in reference_paths(media_root, job):
            remove_file(path)


def remove_directory(path):
    """幂等删除任务目录；只有确认删除成功后才允许删掉对应数据库记录。"""
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return True
    except OSError:
        LOGGER.exception("Unable to remove private job directory %s", path)
        return False
    return True


def clean_expired_jobs(db, media_root, now):
    """分批删除到期任务，先确认媒体删除成功再删除元数据，避免遗留无人管理的文件。"""
    expired = list(db.scalars(select(Job.id).where(Job.expires_at <= now).limit(500)))
    removed = [job_id for job_id in expired if remove_directory(job_directory(media_root, job_id))]
    if removed:
        db.execute(delete(Job).where(Job.id.in_(removed), Job.expires_at <= now))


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
            if job_id not in existing:
                remove_directory(path)
