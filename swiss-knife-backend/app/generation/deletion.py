"""用户删除私有生成记录及任务目录；不影响个人素材库或已经结算的生图额度。"""

import logging
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import log_event
from app.generation.contracts import JobRejected
from app.generation.quota import settle_quota
from app.generation.retention import remove_directory
from app.media.files import job_directory
from app.persistence.models import Job, User

LOGGER = logging.getLogger(__name__)


def delete_job(db: Session, user: User, job_id: UUID, media_root: Path) -> None:
    """锁定归属记录后先删媒体再删元数据，物理清理失败时保留记录以便重试。

    排队任务可取消并归还预留；运行中的 Worker 正在访问任务文件，此时拒绝
    删除，避免一边删除一边写入产生残留。终态删除不退已经实际出图的额度。
    """
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id).with_for_update())
    if job is None:
        raise JobRejected("生成记录不存在或已删除。", 404)
    if job.status == Job.Status.RUNNING:
        raise JobRejected("任务正在生成，请等待结束后再删除。", 409)

    previous_status = job.status
    # 文件清理与数据库不能共享事务；不先删数据库，确保失败后仍有重试入口。
    if not remove_directory(job_directory(media_root, job.id)):
        raise JobRejected("图片文件暂时无法删除，记录已保留，请稍后重试。", 503)
    if previous_status in {Job.Status.QUEUED, Job.Status.UNCERTAIN}:
        settle_quota(db, job, 0)
    db.delete(job)
    db.commit()
    log_event(
        LOGGER,
        logging.INFO,
        "job.deleted",
        "生成记录及对应图片已删除",
        job_id=str(job_id),
        user_id=str(user.id),
        previous_status=previous_status,
    )
