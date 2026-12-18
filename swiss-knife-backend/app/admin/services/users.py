"""账号查询和管理用例；状态、会话、任务结算与操作记录原子提交。"""

import secrets

from fastapi import HTTPException
from sqlalchemy import String, cast, delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.admin.schemas import UserQuotaInput, UserStatusInput, UserVersionInput
from app.admin.serializers import serialize_job
from app.admin.services.events import list_events, record_event
from app.auth.passwords import hash_password
from app.core.system_config import image_retention
from app.generation.quota import lock_policy, prepare_settlements, quota_today, settle_quota
from app.persistence.database import utc_now
from app.persistence.models import (
    AuthSession,
    CreditBalance,
    DailyUsage,
    Job,
    StudioPolicy,
    User,
    UserQuotaOverride,
)
from app.persistence.queries import literal_contains_pattern

PAGE_SIZE = 20


def user_counts(db: Session) -> dict:
    regular = User.is_superuser.is_(False)
    return {
        "total": db.scalar(select(func.count()).select_from(User).where(regular)),
        "active": db.scalar(
            select(func.count()).select_from(User).where(regular, User.is_active.is_(True))
        ),
        "banned": db.scalar(
            select(func.count()).select_from(User).where(regular, User.is_active.is_(False))
        ),
        "custom": db.scalar(
            select(func.count()).select_from(UserQuotaOverride).join(User).where(regular)
        ),
    }


def serialize_user(
    user: User,
    daily_limit: int | None,
    used: int,
    reserved: int,
    credit_used: int,
    credit_reserved: int,
    balance: int,
    balance_reserved: int,
    policy: StudioPolicy,
) -> dict:
    limit = (
        None
        if user.is_superuser
        else (daily_limit if daily_limit is not None else policy.daily_user_limit)
    )
    return {
        "id": user.id,
        "username": user.username,
        "is_superuser": user.is_superuser,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "must_change_password": user.must_change_password,
        "ban_reason": user.ban_reason,
        "version": user.management_version,
        "quota": {
            "limit": limit,
            "daily_limit": daily_limit,
            "default_limit": policy.daily_user_limit,
            "source": "exempt"
            if user.is_superuser
            else ("custom" if daily_limit is not None else "default"),
            "used": used - credit_used,
            "reserved": reserved - credit_reserved,
            "remaining": None
            if limit is None
            else max(0, limit - used + credit_used - reserved + credit_reserved),
            "credit_balance": balance,
            "credit_reserved": balance_reserved,
            "credit_available": balance - balance_reserved,
            "policy_version": policy.version,
        },
    }


def user_query(day):
    return (
        select(
            User,
            UserQuotaOverride.daily_limit,
            func.coalesce(DailyUsage.used, 0),
            func.coalesce(DailyUsage.reserved, 0),
            func.coalesce(DailyUsage.credit_used, 0),
            func.coalesce(DailyUsage.credit_reserved, 0),
            func.coalesce(CreditBalance.balance, 0),
            func.coalesce(CreditBalance.reserved, 0),
        )
        .outerjoin(UserQuotaOverride, UserQuotaOverride.user_id == User.id)
        .outerjoin(CreditBalance, CreditBalance.user_id == User.id)
        .outerjoin(
            DailyUsage,
            (DailyUsage.scope == "user:" + cast(User.id, String)) & (DailyUsage.date == day),
        )
    )


def list_users(
    db: Session,
    page: int = 1,
    q: str = "",
    status: str | None = None,
    quota: str | None = None,
    sort: str = "newest",
) -> dict:
    day = quota_today()
    policy = db.get(StudioPolicy, 1)
    # 超级管理员受保护，不进入普通账号管理列表和分页统计。
    query = user_query(day).where(User.is_superuser.is_(False))
    if q.strip():
        term = q.strip()
        matches = [User.username.ilike(literal_contains_pattern(term), escape="\\")]
        if term.isascii() and term.isdecimal() and len(term) <= 10:
            matches.append(User.id == int(term))
        query = query.where(or_(*matches))
    if status:
        query = query.where(User.is_active.is_(status == "active"))
    if quota == "custom":
        query = query.where(UserQuotaOverride.user_id.is_not(None), User.is_superuser.is_(False))
    elif quota == "default":
        query = query.where(UserQuotaOverride.user_id.is_(None), User.is_superuser.is_(False))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = func.coalesce(DailyUsage.used, 0).desc() if sort == "usage" else User.created_at.desc()
    rows = db.execute(
        query.order_by(order, User.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    ).all()
    return {
        "items": [serialize_user(*row, policy) for row in rows],
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
        "next_page": page + 1 if page * PAGE_SIZE < total else None,
        "stats": user_counts(db),
        "date": day.isoformat(),
    }


def user_detail(user_id: int, db: Session) -> dict:
    row = db.execute(user_query(quota_today()).where(User.id == user_id)).first()
    if row is None:
        raise HTTPException(404, "账号不存在。")
    jobs = list(
        db.scalars(
            select(Job)
            .where(
                Job.user_id == user_id,
                Job.deleted_at.is_(None),
                or_(Job.expires_at.is_(None), Job.expires_at > utc_now()),
            )
            .options(selectinload(Job.images), selectinload(Job.channel))
            .order_by(Job.created_at.desc(), Job.id.desc())
            .limit(5)
        )
    )
    counts = dict(
        db.execute(
            select(Job.status, func.count())
            .where(Job.user_id == user_id, Job.status.in_((Job.Status.QUEUED, Job.Status.RUNNING)))
            .group_by(Job.status)
        ).all()
    )
    return {
        "user": serialize_user(*row, db.get(StudioPolicy, 1)),
        "jobs": [serialize_job(job, row[0].username) for job in jobs],
        "tasks": {"queued": counts.get("queued", 0), "running": counts.get("running", 0)},
        "events": list_events(db, user_id=user_id),
    }


def managed_user(db: Session, user_id: int, expected_version: int) -> User:
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(404, "账号不存在。")
    if user.is_superuser:
        raise HTTPException(403, "超级管理员账号受保护，请在个人中心修改密码。")
    if user.management_version != expected_version:
        raise HTTPException(409, "账号已被修改，请重新加载详情后重试。")
    return user


def update_status(user_id: int, body: UserStatusInput, actor: User, db: Session) -> dict:
    lock_policy(db)
    user = managed_user(db, user_id, body.expected_version)
    if not body.is_active and not body.reason:
        raise HTTPException(422, "请填写封禁原因。")
    if user.is_active == body.is_active:
        return user_detail(user_id, db)
    previous = {"is_active": user.is_active, "reason": user.ban_reason}
    user.is_active = body.is_active
    user.ban_reason = "" if body.is_active else body.reason
    user.management_version += 1
    canceled = 0
    if not user.is_active:
        db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
        jobs = list(
            db.scalars(
                select(Job)
                .where(Job.user_id == user_id, Job.status == Job.Status.QUEUED)
                .order_by(Job.id)
                .with_for_update()
            )
        )
        prepare_settlements(db, jobs)
        for job in jobs:
            settle_quota(db, job, 0)
            job.status = Job.Status.FAILED
            job.error = "账号已封禁，任务未执行，已释放预留额度。"
            job.finished_at = utc_now()
            job.expires_at = job.finished_at + image_retention(db)
            canceled += 1
    record_event(
        db,
        actor,
        "user",
        user_id,
        "user.unban" if body.is_active else "user.ban",
        previous,
        {"is_active": user.is_active, "canceled_queued": canceled},
        body.reason,
    )
    db.commit()
    return user_detail(user_id, db)


def reset_password(user_id: int, body: UserVersionInput, actor: User, db: Session) -> dict:
    user = managed_user(db, user_id, body.expected_version)
    temporary = secrets.token_urlsafe(18)
    user.password_hash = hash_password(temporary)
    user.must_change_password = True
    user.management_version += 1
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
    record_event(
        db, actor, "user", user_id, "user.password_reset", {}, {"must_change_password": True}
    )
    db.commit()
    return {"temporary_password": temporary, "user": user_detail(user_id, db)["user"]}


def update_quota(user_id: int, body: UserQuotaInput, actor: User, db: Session) -> dict:
    policy = lock_policy(db)
    user = managed_user(db, user_id, body.expected_version)
    if policy.version != body.expected_policy_version:
        raise HTTPException(409, "配额规则已变化，请重新加载详情后重试。")
    override = db.get(UserQuotaOverride, user_id)
    previous = override.daily_limit if override is not None else None
    if previous != body.daily_limit:
        if body.daily_limit is None:
            db.delete(override)
        elif override is None:
            db.add(UserQuotaOverride(user_id=user_id, daily_limit=body.daily_limit))
        else:
            override.daily_limit = body.daily_limit
        policy.version += 1
        user.management_version += 1
        record_event(
            db,
            actor,
            "user",
            user_id,
            "quota.update",
            {"daily_limit": previous},
            {"daily_limit": body.daily_limit},
        )
        db.commit()
    return user_detail(user_id, db)
