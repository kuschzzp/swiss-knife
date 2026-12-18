"""服务端会话、签名CSRF与权限依赖；Cookie只携带随机令牌。"""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.persistence.database import get_db, utc_now
from app.persistence.models import AuthSession, User

SESSION_COOKIE = "sessionid"
CSRF_COOKIE = "csrftoken"
SESSION_TTL = timedelta(days=14)
TOKEN_LENGTH = 43


def session_token(request: Request) -> str:
    """仅接受固定长度的随机令牌，尽早排除无效 Cookie，减少无意义数据库查询。"""
    token = request.cookies.get(SESSION_COOKIE, "")
    return token if len(token) == TOKEN_LENGTH else ""


def token_digest(token: str) -> str:
    """将原始会话令牌变为 SHA-256 摘要，数据库泄漏不会直接暴露可用 Cookie。"""
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_signature(secret_key: str, session: str, nonce: str) -> str:
    """把随机数与当前会话绑定签名，阻止攻击者自行构造双提交 Cookie。"""
    return hmac.new(
        secret_key.encode(), f"csrf:{session}:{nonce}".encode(), hashlib.sha256
    ).hexdigest()


def valid_csrf(request: Request, token: str) -> bool:
    """校验签名格式及会话绑定，使用恒定时间比较避免签名匹配的时序泄漏。"""
    nonce, separator, signature = token.partition(".")
    if not separator or len(nonce) != TOKEN_LENGTH or not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False
    expected = csrf_signature(request.app.state.settings.secret_key, session_token(request), nonce)
    return hmac.compare_digest(signature, expected)


def require_csrf(request: Request) -> None:
    """写请求同时验证签名 Cookie 和同源请求头；认证状态本身不能替代 CSRF 校验。"""
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get("X-CSRFToken", "")
    if not valid_csrf(request, cookie) or not hmac.compare_digest(cookie.encode(), header.encode()):
        raise HTTPException(403, "会话校验已失效，请刷新后重试。")


def set_csrf(request: Request, response: Response, token: str) -> None:
    """为当前会话重置可由前端读取的签名 CSRF Cookie；会话切换后旧令牌失效。"""
    settings = request.app.state.settings
    nonce = secrets.token_urlsafe(32)
    signed = f"{nonce}.{csrf_signature(settings.secret_key, token, nonce)}"
    response.set_cookie(
        CSRF_COOKIE,
        signed,
        max_age=int(SESSION_TTL.total_seconds()),
        secure=settings.secure_cookies,
        samesite="lax",
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """解析有效且未过期的服务端会话，并排除已停用账号；未登录返回 None。"""
    token = session_token(request)
    if not token:
        return None
    return db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_digest == token_digest(token),
            AuthSession.expires_at > utc_now(),
            User.is_active.is_(True),
        )
    )


def require_password_user(user: User | None = Depends(current_user)) -> User:
    """将可选身份提升为必须登录的依赖，未登录统一返回 401。"""
    if user is None:
        raise HTTPException(401, "请先登录。")
    return user


def require_user(user: User = Depends(require_password_user)) -> User:
    """强制改密状态在服务端限制全部登录业务，改密和退出单独放行。"""
    if user.must_change_password:
        raise HTTPException(403, "请先修改临时密码。")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    """在登录检查后追加超级管理员权限校验，避免每个后台入口重复实现权限判断。"""
    if not user.is_superuser:
        raise HTTPException(403, "需要超级管理员权限。")
    return user


def revoke_session(request: Request, db: Session) -> None:
    """删除当前令牌对应的服务端会话，事务提交由登录或退出用例负责。"""
    token = session_token(request)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_digest == token_digest(token)))


def start_session(request: Request, response: Response, db: Session, user: User) -> None:
    """撤销当前会话并创建新令牌，提交成功后才设置登录 Cookie，防止会话固定攻击。"""
    revoke_session(request, db)
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_digest=token_digest(token), user_id=user.id, expires_at=utc_now() + SESSION_TTL
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="lax",
    )
    set_csrf(request, response, token)


def session_payload(db: Session, user: User | None) -> dict:
    """仅返回用户名、角色和额度摘要；密码哈希、会话摘要均不会进入响应。"""
    from app.core.system_config import public_settings

    settings = public_settings(db)
    if user is None:
        return {"user": None, "quota": None, "settings": settings}

    from app.generation.quota import user_quota

    return {
        "settings": settings,
        "user": {
            "username": user.username,
            "is_superuser": user.is_superuser,
            **({"must_change_password": True} if user.must_change_password else {}),
            **(
                {"avatar_url": f"/api/profile/avatar/{user.avatar_image}/"}
                if user.avatar_image
                else {}
            ),
        },
        "quota": user_quota(db, user),
    }
