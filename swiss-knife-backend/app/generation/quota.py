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
from app.persistence.models import (
    CreditBalance,
    DailyUsage,
    Job,
    StudioPolicy,
    User,
    UserQuotaOverride,
)
from app.redemption.balance import lock_balance, record_entry


def quota_today() -> date:
    """将统一 UTC 时钟转换为北京时间日期，作为个人与全站额度的共同日历键。"""
    return utc_now().astimezone(BEIJING).date()


def user_scope(user_id: int) -> str:
    """生成与全站 scope 隔离的个人额度键，防止用户编号和系统范围冲突。"""
    return f"user:{user_id}"


def lock_policy(db: Session) -> StudioPolicy:
    """策略修改、账号封禁和新任务提交的共同事务入口，刷新身份映射中的旧值。"""
    return db.scalar(
        select(StudioPolicy)
        .where(StudioPolicy.id == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def effective_user_limit(db: Session, user: User, policy: StudioPolicy | None = None) -> int:
    override = db.get(UserQuotaOverride, user.id)
    return (
        override.daily_limit
        if override is not None
        else (policy or db.get(StudioPolicy, 1)).daily_user_limit
    )


def lock_generation_user(db: Session, user: User) -> User:
    """锁顺序为策略、账号、任务/用量；防止已通过认证的旧请求越过封禁或重置。"""
    lock_policy(db)
    current = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if current is None or not current.is_active:
        raise JobRejected("账号已停用，请重新登录。", 401)
    if current.must_change_password:
        raise JobRejected("请先修改临时密码。", 403)
    return current


def user_quota(db: Session, user: User) -> dict:
    """查询当日可用张数，已预留但未完成的任务也消耗可用额度；管理员返回无限制。"""
    if user.is_superuser:
        return {
            "limit": None,
            "remaining": None,
            "free_remaining": None,
            "credit_balance": 0,
            "credit_reserved": 0,
            "credit_available": 0,
        }
    limit = effective_user_limit(db, user)
    usage = db.scalar(
        select(DailyUsage).where(
            DailyUsage.date == quota_today(), DailyUsage.scope == user_scope(user.id)
        )
    )
    remaining = (
        max(0, limit - usage.used + usage.credit_used - usage.reserved + usage.credit_reserved)
        if usage
        else limit
    )
    balance = db.get(CreditBalance, user.id)
    credits, reserved = (balance.balance, balance.reserved) if balance else (0, 0)
    return {
        "limit": limit,
        "remaining": remaining + credits - reserved,
        "free_remaining": remaining,
        "credit_balance": credits,
        "credit_reserved": reserved,
        "credit_available": credits - reserved,
    }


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
        .execution_options(populate_existing=True)
    )


def reserve_quota(db: Session, user: User, quota_date: date, count: int, job_id=None) -> int:
    """在同一事务中检查并预留全站与个人额度，调用方只有提交任务成功后才提交。"""
    policy = lock_policy(db)
    # 所有额度修改都先锁全站、再锁个人，固定锁顺序以降低并发死锁风险。
    site = lock_usage(db, quota_date, SITE_SCOPE)
    account = lock_usage(db, quota_date, user_scope(user.id))
    if site.used + site.reserved + count > policy.daily_site_limit:
        raise JobRejected("今日全站生图额度已满，请明天再试。", 429)
    free = max(
        0,
        effective_user_limit(db, user, policy)
        - account.used
        + account.credit_used
        - account.reserved
        + account.credit_reserved,
    )
    credits = max(0, count - free)
    if credits:
        balance = lock_balance(db, user.id)
        if balance.balance - balance.reserved < credits:
            raise JobRejected("每日免费额度和永久余额不足，请前往个人中心兑换。", 429)
        balance.reserved += credits
        record_entry(db, balance, "reserve", str(job_id), 0, credits)
    site.reserved += count
    account.reserved += count
    site.credit_reserved += credits
    account.credit_reserved += credits
    return credits


def prepare_settlements(db: Session, jobs: list[Job]) -> None:
    """批量结算先取得全部日账本，再按用户排序锁余额，避免跨日/跨用户反向等待。"""
    pending = [job for job in jobs if not job.quota_exempt and not job.quota_settled]
    pairs = {
        (job.quota_date, scope)
        for job in pending
        for scope in (SITE_SCOPE, user_scope(job.user_id))
    }
    for day, scope in sorted(pairs):
        lock_usage(db, day, scope)
    for user_id in sorted({job.user_id for job in pending if job.credit_reserved}):
        lock_balance(db, user_id)


def settle_quota(db: Session, job: Job, actual_count: int) -> None:
    """按任务最初的额度日期结算，释放预留张数并增加实际落盘数量，不按完成日重算。"""
    if job.quota_settled:
        return
    job.quota_settled = True
    if job.quota_exempt:
        return
    credits = job.credit_reserved
    actual_credits = max(0, actual_count - (job.count - credits))
    for scope in (SITE_SCOPE, user_scope(job.user_id)):
        usage = lock_usage(db, job.quota_date, scope)
        usage.reserved -= job.count
        usage.used += actual_count
        usage.credit_reserved -= credits
        usage.credit_used += actual_credits
    if credits:
        balance = lock_balance(db, job.user_id)
        balance.reserved -= credits
        balance.balance -= actual_credits
        record_entry(db, balance, "settle", str(job.id), -actual_credits, -credits)
