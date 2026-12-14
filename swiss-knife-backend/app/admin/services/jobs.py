"""后台任务查询服务：组合身份、渠道、日期和状态筛选，预加载图片避免 N+1。"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.admin.serializers import serialize_job
from app.generation.constants import BEIJING
from app.persistence.models import Job, User
from app.persistence.queries import literal_contains_pattern

PAGE_SIZE = 24


def list_jobs(
    db: Session,
    page: int = 1,
    status: str | None = None,
    q: str = "",
    channel_id: int | None = None,
    user_id: int | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
):
    """组合后台筛选并稳定分页；结束日使用下一日本地零点的开区间边界。"""
    query = (
        select(Job, User.username)
        .join(User, User.id == Job.user_id)
        .where(Job.deleted_at.is_(None))
    )
    if status == "failed":
        query = query.where(Job.status.in_(["failed", "uncertain"]))
    elif status is not None:
        query = query.where(Job.status == status)
    if channel_id is not None:
        query = query.where(Job.channel_id == channel_id)
    if user_id is not None:
        query = query.where(Job.user_id == user_id)
    if created_from and created_to and created_from > created_to:
        raise HTTPException(422, "开始日期不能晚于结束日期。")
    if created_from:
        if created_from == date.min:
            raise HTTPException(422, "开始日期超出支持范围。")
        start = datetime.combine(created_from, datetime.min.time(), BEIJING).astimezone(UTC)
        query = query.where(Job.created_at >= start)
    if created_to:
        if created_to == date.max:
            raise HTTPException(422, "结束日期超出支持范围。")
        end = datetime.combine(
            created_to + timedelta(days=1), datetime.min.time(), BEIJING
        ).astimezone(UTC)
        query = query.where(Job.created_at < end)
    if q.strip():
        term = q.strip()
        pattern = literal_contains_pattern(term)
        matches = [
            User.username.ilike(pattern, escape="\\"),
            Job.model_name.ilike(pattern, escape="\\"),
            Job.prompt.ilike(pattern, escape="\\"),
            Job.channel_name.ilike(pattern, escape="\\"),
        ]
        try:
            matches.append(Job.id == UUID(term))
        except ValueError:
            pass
        query = query.where(or_(*matches))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    query = query.options(selectinload(Job.images), selectinload(Job.channel))
    query = query.order_by(Job.created_at.desc(), Job.id.desc()).offset((page - 1) * PAGE_SIZE)
    records = db.execute(query.limit(PAGE_SIZE + 1)).all()
    return {
        "items": [serialize_job(job, username) for job, username in records[:PAGE_SIZE]],
        "next_page": page + 1 if len(records) > PAGE_SIZE else None,
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
    }


def job_detail(job_id: UUID, db: Session):
    """预加载图片与渠道后读取指定任务，不存在或已清理时返回 404。"""
    record = db.execute(
        select(Job, User.username)
        .join(User, User.id == Job.user_id)
        .where(Job.id == job_id, Job.deleted_at.is_(None))
        .options(selectinload(Job.images), selectinload(Job.channel))
    ).first()
    if record is None:
        raise HTTPException(404, "任务不存在或已过期。")
    return serialize_job(*record)
