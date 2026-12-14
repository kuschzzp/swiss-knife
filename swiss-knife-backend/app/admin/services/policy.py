"""配额策略服务：更新全站配置，不直接修改用户已用量或任务预留额度。"""

import hashlib
import hmac
import json
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin.schemas import PolicyInput, PolicySaveInput
from app.admin.serializers import serialize_policy
from app.admin.services.common import get_record
from app.admin.services.events import list_events, record_event
from app.admin.services.users import user_counts
from app.generation.constants import BEIJING, SITE_SCOPE
from app.generation.quota import lock_policy, quota_today
from app.persistence.database import utc_now
from app.persistence.models import DailyUsage, StudioPolicy, User


def read_policy(db: Session):
    """读取站点唯一策略记录。"""
    return serialize_policy(get_record(db, StudioPolicy, 1))


def site_usage(db: Session, policy: StudioPolicy) -> dict:
    day = quota_today()
    usage = db.scalar(
        select(DailyUsage).where(DailyUsage.date == day, DailyUsage.scope == SITE_SCOPE)
    )
    used, reserved = (usage.used, usage.reserved) if usage else (0, 0)
    return {
        "date": day.isoformat(),
        "used": used,
        "reserved": reserved,
        "remaining": max(0, policy.daily_site_limit - used - reserved),
        "updated_at": utc_now().isoformat(),
        "reset_at": datetime.combine(
            day + timedelta(days=1), datetime.min.time(), BEIJING
        ).isoformat(),
    }


def overview(db: Session) -> dict:
    policy = lock_policy(db)
    counts = user_counts(db)
    return {
        "policy": {**serialize_policy(policy), "version": policy.version},
        "usage": site_usage(db, policy),
        "following_users": counts["total"] - counts["custom"],
        "custom_users": counts["custom"],
        "events": list_events(db, quota_only=True),
    }


def preview(body: PolicyInput, db: Session, secret: str) -> dict:
    policy = lock_policy(db)
    counts = user_counts(db)
    current = {**serialize_policy(policy), "version": policy.version}
    proposed = {
        "daily_user_limit": body.daily_user_limit,
        "daily_site_limit": body.daily_site_limit,
    }
    data = {
        "before": current,
        "after": proposed,
        "following_users": counts["total"] - counts["custom"],
        "custom_users": counts["custom"],
        "date": quota_today().isoformat(),
    }
    token = hmac.new(
        secret.encode(), json.dumps(data, sort_keys=True).encode(), hashlib.sha256
    ).hexdigest()
    return {**data, "usage": site_usage(db, policy), "preview_token": token}


def write_policy(body: PolicySaveInput, db: Session, actor: User, secret: str):
    """预览和保存共同校验策略版本、账号分类、目标数值及日期，不覆盖并发修改。"""
    current = preview(body, db, secret)
    if not hmac.compare_digest(current["preview_token"], body.preview_token):
        raise HTTPException(409, "规则或账号额度分类已变化，请重新预览后保存。")
    policy = db.get(StudioPolicy, 1)
    previous = serialize_policy(policy)
    updated = current["after"]
    if previous != updated:
        policy.daily_user_limit = body.daily_user_limit
        policy.daily_site_limit = body.daily_site_limit
        policy.version += 1
        record_event(db, actor, "policy", 1, "policy.update", previous, updated)
        db.commit()
    return overview(db)
