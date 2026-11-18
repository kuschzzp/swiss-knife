"""认证与权限边界：密码哈希、签名 CSRF、服务端会话和登录限流。

Cookie 仅携带随机会话令牌，数据库只存令牌摘要；普通登录与后台登录共享
凭据校验，管理员权限在会话建立前独立检查，避免低权限账号进入后台。"""

import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import timedelta
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth_challenges import consume_challenge, issue_challenge
from .db import get_db, upsert_insert, utc_now
from .models import AuthAttempt, AuthSession, User

router = APIRouter(prefix="/api")
SESSION_COOKIE = "sessionid"
CSRF_COOKIE = "csrftoken"
SESSION_TTL = timedelta(days=14)
TOKEN_LENGTH = 43
PASSWORD_HASHER = PasswordHasher()
DUMMY_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))
USERNAME = re.compile(r"^[\w.@+\-]{1,150}$")


def normalize_username(username: str) -> str:
    """统一全角等兼容字符并校验用户名；大小写折叠由调用方生成唯一查询键。"""
    result = unicodedata.normalize("NFKC", username).strip()
    if not USERNAME.fullmatch(result):
        raise ValueError("请输入 1 至 150 个有效字符作为用户名。")
    return result


def hash_password(password: str) -> str:
    """校验注册密码约束并生成 Argon2 哈希；不保存或返回明文密码。"""
    if len(password) < 8 or len(password) > 256 or password.isdecimal():
        raise ValueError("密码应为 8 至 256 个字符，且不能全为数字。")
    return PASSWORD_HASHER.hash(password)


def password_matches(stored_hash: str, password: str) -> bool:
    """使用 Argon2 校验，遇到非法旧哈希也统一视为凭据不匹配。"""
    try:
        return PASSWORD_HASHER.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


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


def require_user(user: User | None = Depends(current_user)) -> User:
    """将可选身份提升为必须登录的依赖，未登录统一返回 401。"""
    if user is None:
        raise HTTPException(401, "请先登录。")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    """在登录检查后追加超级管理员权限校验，避免每个后台入口重复实现权限判断。"""
    if not user.is_superuser:
        raise HTTPException(403, "需要超级管理员权限。")
    return user


class Credentials(BaseModel):
    """登录输入边界，限制字段长度以控制密码哈希和数据库查询成本。"""

    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


class LoginCredentials(Credentials):
    """所有登录请求必须携带服务端签发的一次性验证码。"""

    captcha_id: UUID
    captcha_answer: str = Field(min_length=1, max_length=12)


class RegistrationCredentials(LoginCredentials):
    """注册在验证码基础上额外要求逐字符确认密码。"""

    password_confirmation: str = Field(min_length=1, max_length=256)


@router.get("/login/captcha/")
def login_captcha(request: Request, response: Response, db: Session = Depends(get_db)):
    """普通登录验证码单独签发，与注册和后台挑战互不接受。"""
    allow_auth_attempt(request, db, "login-captcha", 30)
    return issue_challenge(request, response, db, "login")


@router.get("/admin/login/captcha/")
def admin_login_captcha(request: Request, response: Response, db: Session = Depends(get_db)):
    """后台登录验证码使用独立浏览器令牌与签名用途。"""
    allow_auth_attempt(request, db, "admin-login-captcha", 30)
    return issue_challenge(request, response, db, "admin/login")


@router.get("/register/captcha/")
def registration_captcha(request: Request, response: Response, db: Session = Depends(get_db)):
    """签发可刷新的短期图形验证码，发放限流与登录尝试计数相互独立。"""
    allow_auth_attempt(request, db, "captcha", 30)
    return issue_challenge(request, response, db)


def allow_auth_attempt(request: Request, db: Session, action: str, limit: int) -> None:
    """按动作和来源地址限制十分钟尝试次数。

    地址经 HMAC 后持久化，避免直接记录 IP；计数行加锁并立即提交，确保
    后续密码错误或业务回滚不会撤销已经消耗的尝试次数。"""
    settings = request.app.state.settings
    address = request.client.host if request.client else ""
    if settings.trust_proxy:
        address = request.headers.get("X-Real-IP") or address
    key = hmac.new(
        settings.secret_key.encode(), f"auth:{action}:{address}".encode(), hashlib.sha256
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
    if user is None:
        return {"user": None, "quota": None}

    from .jobs import user_quota

    return {
        "user": {"username": user.username, "is_superuser": user.is_superuser},
        "quota": user_quota(db, user),
    }


@router.get("/session/")
def session(
    request: Request,
    response: Response,
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
):
    """读取会话并按需补签 CSRF；匿名用户也需要先访问此入口再注册或登录。"""
    if not valid_csrf(request, request.cookies.get(CSRF_COOKIE, "")):
        set_csrf(request, response, session_token(request))
    return session_payload(db, user)


@router.post("/register/", status_code=201, dependencies=[Depends(require_csrf)])
def register(
    credentials: RegistrationCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """创建普通用户并建立会话；预留管理员名不可注册，唯一约束处理并发重名。"""
    allow_auth_attempt(request, db, "register", 10)
    if not hmac.compare_digest(
        credentials.password.encode(), credentials.password_confirmation.encode()
    ):
        raise HTTPException(400, "两次输入的密码不一致。")
    consume_challenge(request, db, credentials.captcha_id, credentials.captcha_answer)
    try:
        username = normalize_username(credentials.username)
        username_key = username.casefold()
        if username_key == normalize_username(request.app.state.settings.admin_username).casefold():
            raise ValueError("这个用户名已被使用。")
        password_hash = hash_password(credentials.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    user = User(username=username, username_key=username_key, password_hash=password_hash)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "这个用户名已被使用。") from exc
    start_session(request, response, db, user)
    return session_payload(db, user)


def authenticate_user(credentials: Credentials, request: Request, db: Session) -> User:
    """校验普通和管理员登录的共同凭据。

    用户不存在时仍校验一份随机虚拟哈希，降低按耗时枚举账号的风险；
    账号不存在、密码错误和账号停用对外使用相同提示。"""
    try:
        username = normalize_username(credentials.username).casefold()
    except ValueError as exc:
        raise HTTPException(401, "用户名或密码不正确。") from exc
    user = db.scalar(select(User).where(User.username_key == username))
    matches = password_matches(user.password_hash if user else DUMMY_HASH, credentials.password)
    if user is None or not matches or not user.is_active:
        raise HTTPException(401, "用户名或密码不正确。")
    return user


@router.post("/login/", dependencies=[Depends(require_csrf)])
def login(
    credentials: LoginCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """普通用户登录入口；权限角色由已验证的数据库账号决定。"""
    allow_auth_attempt(request, db, "login", 30)
    consume_challenge(request, db, credentials.captcha_id, credentials.captcha_answer, "login")
    user = authenticate_user(credentials, request, db)
    start_session(request, response, db, user)
    return session_payload(db, user)


@router.post("/admin/login/", dependencies=[Depends(require_csrf)])
def login_admin(
    credentials: LoginCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """后台登录入口；确认超级管理员身份后再建立会话，拒绝普通账号。"""
    # 共用登录尝试窗口，避免前后台切换使密码猜测额度翻倍。
    allow_auth_attempt(request, db, "login", 30)
    consume_challenge(
        request, db, credentials.captcha_id, credentials.captcha_answer, "admin/login"
    )
    user = authenticate_user(credentials, request, db)
    if not user.is_superuser:
        raise HTTPException(403, "请使用管理员账号登录。")
    start_session(request, response, db, user)
    return session_payload(db, user)


@router.post("/logout/", dependencies=[Depends(require_csrf)])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """撤销服务端会话并清除 Cookie，同时重新签发匿名 CSRF 供下一次登录使用。"""
    revoke_session(request, db)
    db.commit()
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="lax",
    )
    set_csrf(request, response, "")
    return session_payload(db, None)
