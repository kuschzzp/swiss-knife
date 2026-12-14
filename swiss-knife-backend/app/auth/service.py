"""认证用例服务：持久化登录限流与共同凭据校验，不装配HTTP路由。"""

import hashlib
import hmac
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import DUMMY_HASH, normalize_username, password_matches
from app.auth.schemas import Credentials
from app.persistence.database import upsert_insert, utc_now
from app.persistence.models import AuthAttempt, User


def allow_auth_attempt(
    request: Request, db: Session, action: str, limit: int, *, subject: str | None = None
) -> None:
    """按动作和来源地址限制十分钟尝试次数。

    地址经 HMAC 后持久化，避免直接记录 IP；计数行加锁并立即提交，确保
    后续密码错误或业务回滚不会撤销已经消耗的尝试次数。"""
    settings = request.app.state.settings
    address = request.client.host if request.client else ""
    if settings.trust_proxy:
        address = request.headers.get("X-Real-IP") or address
    key = hmac.new(
        settings.secret_key.encode(),
        f"auth:{action}:{subject if subject is not None else address}".encode(),
        hashlib.sha256,
    ).hexdigest()
    now = utc_now()

    db.execute(
        upsert_insert(db, AuthAttempt)
        .values(key=key, window_start=now, count=0)
        .on_conflict_do_nothing(index_elements=[AuthAttempt.key])
    )
    attempt = db.scalar(select(AuthAttempt).where(AuthAttempt.key == key).with_for_update())
    if attempt.window_start <= now - timedelta(minutes=10):
        attempt.window_start = now
        attempt.count = 0
    if attempt.count >= limit:
        db.rollback()
        raise HTTPException(429, "尝试次数过多，请稍后再试。")
    attempt.count += 1
    db.commit()


def authenticate_user(credentials: Credentials, request: Request, db: Session) -> User:
    """校验普通和管理员登录的共同凭据。

    用户不存在时仍校验一份随机虚拟哈希，降低按耗时枚举账号的风险；
    账号不存在、密码错误和账号停用对外使用相同提示。"""
    try:
        username = normalize_username(credentials.username).casefold()
    except ValueError as exc:
        raise HTTPException(401, "用户名或密码不正确。") from exc
    user = db.scalar(
        select(User)
        .where(User.username_key == username)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    matches = password_matches(user.password_hash if user else DUMMY_HASH, credentials.password)
    if user is None or not matches or not user.is_active:
        raise HTTPException(401, "用户名或密码不正确。")
    user.last_login_at = utc_now()
    return user
