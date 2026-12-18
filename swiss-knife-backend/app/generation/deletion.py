"""用户删除私有生成记录及任务目录；不影响个人素材库或已经结算的生图额度。"""

import logging
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import log_event
from app.core.system_config import image_retention
from app.generation.contracts import JobRejected
from app.generation.quota import settle_quota
from app.generation.retention import remove_directory
from app.media.files import job_directory
from app.persistence.database import utc_now
from app.persistence.models import Job, User

LOGGER = logging.getLogger(__name__)


def delete_job(db: Session, user: User, job_id: UUID, media_root: Path) -> None:
    """锁定归属记录后先删媒体再隐藏元数据，物理清理失败时保留记录以便重试。

    排队任务尚未产生统计，取消后直接删除；终态任务只标记 deleted_at，并清除
    提示词、参考图和错误等个人内容，保留匿名统计供运营概览继续聚合。运行中的
    Worker 正在访问任务文件，此时拒绝删除。终态删除不退已经实际出图的额度。
    """
    job = db.scalar(
        select(Job)
        .where(Job.id == job_id, Job.user_id == user.id, Job.deleted_at.is_(None))
        .with_for_update()
    )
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
    if previous_status == Job.Status.QUEUED:
        # 排队任务没有生成结果，不进入统计；取消后直接移除。
        db.delete(job)
    else:
        now = utc_now()
        if previous_status == Job.Status.UNCERTAIN:
            # 旧版待确认记录按失败口径保留，避免清理程序再次改写统计时间。
            job.status = Job.Status.FAILED
            job.finished_at = job.finished_at or now
            job.expires_at = job.expires_at or job.finished_at + image_retention(db)
        job.deleted_at = now
        # 重新生成使用独立请求编号；删除后旧编号不再参与幂等比较。
        job.request_id = uuid4()
        job.prompt = ""
        job.channel_name = ""
        job.reference_digest = ""
        job.reference_extension = ""
        job.reference_images = []
        job.mask_extension = ""
        job.mask_digest = ""
        job.markup_extension = ""
        job.markup_digest = ""
        job.usage = {}
        job.actual = {}
        job.error = ""
        job.expires_at = job.expires_at or now + image_retention(db)
    db.commit()
    log_event(
        LOGGER,
        logging.INFO,
        "job.deleted",
        "生成记录及对应图片已删除",
        job_id=str(job_id),
        user_id=str(user.id),
        previous_status=previous_status,
        statistics_retained=previous_status != Job.Status.QUEUED,
    )
