"""每日额度的查询、预留和实际出图结算。

额度修改由调用方持有事务；这里使用额度行锁，不主动提交，确保提交任务
与预留额度能够一起成功或一起回滚。超级管理员是否豁免由用例入口决定。
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.generation.constants import BEIJING, SITE_SCOPE
from app.generation.contracts import JobRejected
from app.persistence.database import upsert_insert, utc_now
from app.persistence.models import DailyUsage, Job, StudioPolicy, User


def quota_today() -> date:
    """将统一 UTC 时钟转换为北京时间日期，作为个人与全站额度的共同日历键。"""
    return utc_now().astimezone(BEIJING).date()


def user_scope(user_id: int) -> str:
    """生成与全站 scope 隔离的个人额度键，防止用户编号和系统范围冲突。"""
    return f"user:{user_id}"


def user_quota(db: Session, user: User) -> dict:
    """查询当日可用张数，已预留但未完成的任务也消耗可用额度；管理员返回无限制。"""
    if user.is_superuser:
        return {"limit": None, "remaining": None}
    limit = db.get(StudioPolicy, 1).daily_user_limit
    usage = db.scalar(
        select(DailyUsage).where(
            DailyUsage.date == quota_today(), DailyUsage.scope == user_scope(user.id)
        )
    )
    remaining = max(0, limit - usage.used - usage.reserved) if usage else limit
    return {"limit": limit, "remaining": remaining}


def lock_usage(db: Session, quota_date: date, scope: str) -> DailyUsage:
    """原子补齐缺失额度行再加锁读取，避免并发首次提交时创建重复计数器。"""
    db.execute(
        upsert_insert(db, DailyUsage)
        .values(date=quota_date, scope=scope, used=0, reserved=0)
        .on_conflict_do_nothing(index_elements=[DailyUsage.date, DailyUsage.scope])
    )
    return db.scalar(
        select(DailyUsage)
        .where(DailyUsage.date == quota_date, DailyUsage.scope == scope)
        .with_for_update()
    )


def reserve_quota(db: Session, user: User, quota_date: date, count: int) -> None:
    """在同一事务中检查并预留全站与个人额度，调用方只有提交任务成功后才提交。"""
    # 所有额度修改都先锁全站、再锁个人，固定锁顺序以降低并发死锁风险。
    site = lock_usage(db, quota_date, SITE_SCOPE)
    account = lock_usage(db, quota_date, user_scope(user.id))
    policy = db.get(StudioPolicy, 1)
    if account.used + account.reserved + count > policy.daily_user_limit:
        raise JobRejected("今日个人生图额度不足。", 429)
    if site.used + site.reserved + count > policy.daily_site_limit:
        raise JobRejected("今日全站生图额度已满，请明天再试。", 429)
    site.reserved += count
    account.reserved += count


def settle_quota(db: Session, job: Job, actual_count: int) -> None:
    """按任务最初的额度日期结算，释放预留张数并增加实际落盘数量，不按完成日重算。"""
    if job.quota_exempt:
        return
    for scope in (SITE_SCOPE, user_scope(job.user_id)):
        usage = lock_usage(db, job.quota_date, scope)
        usage.reserved -= job.count
        usage.used += actual_count
