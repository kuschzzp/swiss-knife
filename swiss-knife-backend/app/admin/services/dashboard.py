"""运营统计服务：以北京时间划分自然日，以 UTC 查询持久化时间。"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.generation.constants import BEIJING, SITE_SCOPE
from app.generation.quota import quota_today
from app.persistence.models import Channel, DailyUsage, GeneratedAsset, ImageModel, Job, User


def count_rows(model, *filters):
    """构造可组合计数子查询，让概览多个总数在同一条数据库语句中读取。"""
    return select(func.count()).select_from(model).where(*filters).scalar_subquery()


def activity_summary(db: Session, today: date) -> dict:
    """按北京时间统计近七日趋势；旧版待确认记录统一归入失败，保持各项统计口径一致。"""
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    start = datetime.combine(days[0], datetime.min.time(), BEIJING).astimezone(UTC)
    end = datetime.combine(today + timedelta(days=1), datetime.min.time(), BEIJING).astimezone(UTC)
    trend = {
        day: {
            "date": day.isoformat(),
            "label": day.strftime("%m/%d"),
            "succeeded": 0,
            "failed": 0,
            "images": 0,
            "submitted": 0,
        }
        for day in days
    }
    asset_counts = (
        select(GeneratedAsset.job_id.label("job_id"), func.count().label("count"))
        .group_by(GeneratedAsset.job_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Job.created_at,
            Job.started_at,
            Job.finished_at,
            Job.status,
            Job.model_name,
            func.coalesce(asset_counts.c.count, 0).label("image_count"),
        )
        .outerjoin(asset_counts, asset_counts.c.job_id == Job.id)
        .where(or_(Job.created_at >= start, Job.finished_at >= start))
    )
    model_usage = {}
    durations = []
    succeeded = failed = total_images = 0
    for job in rows:
        submitted_day = job.created_at.astimezone(BEIJING).date()
        if submitted_day in trend:
            trend[submitted_day]["submitted"] += 1
            model_usage[job.model_name] = model_usage.get(job.model_name, 0) + 1
        finished_day = job.finished_at.astimezone(BEIJING).date() if job.finished_at else None
        if finished_day not in trend:
            continue
        if job.status == "succeeded":
            trend[finished_day]["succeeded"] += 1
            trend[finished_day]["images"] += job.image_count
            succeeded += 1
            total_images += job.image_count
        elif job.status in {"failed", "uncertain"}:
            trend[finished_day]["failed"] += 1
            failed += 1
        if job.started_at and job.status in {"succeeded", "failed", "uncertain"}:
            durations.append(max(0, (job.finished_at - job.started_at).total_seconds()))
    status_counts = dict(
        db.execute(
            select(Job.status, func.count())
            .where(
                Job.created_at >= start,
                Job.created_at < end,
            )
            .group_by(Job.status)
        ).all()
    )
    # 兼容清理程序尚未转换的旧终态，不再单独返回第五个同名失败分类。
    status_counts["failed"] = status_counts.get("failed", 0) + status_counts.pop("uncertain", 0)
    return {
        "trend": list(trend.values()),
        "statuses": [
            {"status": status, "count": status_counts.get(status, 0)}
            for status in ("queued", "running", "succeeded", "failed")
        ],
        "model_usage": [
            {"model": model, "count": count}
            for model, count in sorted(model_usage.items(), key=lambda item: (-item[1], item[0]))
        ],
        "total_images": total_images,
        "success_rate": round(succeeded * 100 / (succeeded + failed), 1)
        if succeeded + failed
        else None,
        "average_duration_seconds": round(sum(durations) / len(durations), 1)
        if durations
        else None,
    }


def dashboard(db: Session):
    """读取当日站点用量、全站总数和近七日趋势，不修改配额或任务状态。"""
    today = quota_today()
    day_start = datetime.combine(today, datetime.min.time(), BEIJING).astimezone(UTC)
    usage = db.scalar(
        select(DailyUsage).where(DailyUsage.date == today, DailyUsage.scope == SITE_SCOPE)
    )
    counts = (
        db.execute(
            select(
                count_rows(User).label("users"),
                count_rows(Channel).label("channels"),
                count_rows(ImageModel).label("models"),
                count_rows(Job, Job.status == "queued").label("queued"),
                count_rows(Job, Job.status == "running").label("running"),
                count_rows(Job, Job.status == "succeeded", Job.finished_at >= day_start).label(
                    "succeeded_today"
                ),
                count_rows(
                    Job, Job.status.in_(["failed", "uncertain"]), Job.finished_at >= day_start
                ).label("failed_today"),
            )
        )
        .mappings()
        .one()
    )
    return {
        **counts,
        "daily_site_used": usage.used if usage is not None else 0,
        "daily_site_reserved": usage.reserved if usage is not None else 0,
        **activity_summary(db, today),
    }
