import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
    result = unicodedata.normalize("NFKC", username).strip()
    if not USERNAME.fullmatch(result):
        raise ValueError("请输入 1 至 150 个有效字符作为用户名。")
    return result


def hash_password(password: str) -> str:
    if len(password) < 8 or len(password) > 256 or password.isdecimal():
        raise ValueError("密码应为 8 至 256 个字符，且不能全为数字。")
    return PASSWORD_HASHER.hash(password)


def password_matches(stored_hash: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def session_token(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE, "")
    return token if len(token) == TOKEN_LENGTH else ""


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_signature(secret_key: str, session: str, nonce: str) -> str:
    return hmac.new(secret_key.encode(), f"csrf:{session}:{nonce}".encode(), hashlib.sha256).hexdigest()


def valid_csrf(request: Request, token: str) -> bool:
    nonce, separator, signature = token.partition(".")
    if not separator or len(nonce) != TOKEN_LENGTH or not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False
    expected = csrf_signature(request.app.state.settings.secret_key, session_token(request), nonce)
    return hmac.compare_digest(signature, expected)


def require_csrf(request: Request) -> None:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get("X-CSRFToken", "")
    if not valid_csrf(request, cookie) or not hmac.compare_digest(cookie.encode(), header.encode()):
        raise HTTPException(403, "会话校验已失效，请刷新后重试。")


def set_csrf(request: Request, response: Response, token: str) -> None:
    settings = request.app.state.settings
    nonce = secrets.token_urlsafe(32)
    signed = f"{nonce}.{csrf_signature(settings.secret_key, token, nonce)}"
    response.set_cookie(
        CSRF_COOKIE, signed, max_age=int(SESSION_TTL.total_seconds()),
        secure=settings.secure_cookies, samesite="lax",
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = session_token(request)
    if not token:
        return None
    return db.scalar(
        select(User).join(AuthSession, AuthSession.user_id == User.id).where(
            AuthSession.token_digest == token_digest(token),
            AuthSession.expires_at > utc_now(),
            User.is_active.is_(True),
        )
    )


def require_user(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(401, "请先登录。")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if not user.is_superuser:
        raise HTTPException(403, "需要超级管理员权限。")
    return user


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


def allow_auth_attempt(request: Request, db: Session, action: str, limit: int) -> None:
    settings = request.app.state.settings
    address = request.client.host if request.client else ""
    if settings.trust_proxy:
        address = request.headers.get("X-Real-IP") or address
    key = hmac.new(settings.secret_key.encode(), f"auth:{action}:{address}".encode(), hashlib.sha256).hexdigest()
    now = utc_now()

    db.execute(
        upsert_insert(db, AuthAttempt).values(key=key, window_start=now, count=0)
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
    token = session_token(request)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_digest == token_digest(token)))


def start_session(request: Request, response: Response, db: Session, user: User) -> None:
    revoke_session(request, db)
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_digest=token_digest(token), user_id=user.id, expires_at=utc_now() + SESSION_TTL))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE, token, max_age=int(SESSION_TTL.total_seconds()), httponly=True,
        secure=request.app.state.settings.secure_cookies, samesite="lax",
    )
    set_csrf(request, response, token)


def session_payload(db: Session, user: User | None) -> dict:
    if user is None:
        return {"user": None, "quota": None}

    from .jobs import user_quota

    return {"user": {"username": user.username, "is_superuser": user.is_superuser}, "quota": user_quota(db, user)}


@router.get("/session/")
def session(request: Request, response: Response, user: User | None = Depends(current_user), db: Session = Depends(get_db)):
    if not valid_csrf(request, request.cookies.get(CSRF_COOKIE, "")):
        set_csrf(request, response, session_token(request))
    return session_payload(db, user)


@router.post("/register/", status_code=201, dependencies=[Depends(require_csrf)])
def register(credentials: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    allow_auth_attempt(request, db, "register", 10)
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
    allow_auth_attempt(request, db, "login", 30)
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
def login(credentials: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    user = authenticate_user(credentials, request, db)
    start_session(request, response, db, user)
    return session_payload(db, user)


@router.post("/admin/login/", dependencies=[Depends(require_csrf)])
def login_admin(credentials: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    user = authenticate_user(credentials, request, db)
    if not user.is_superuser:
        raise HTTPException(403, "请使用管理员账号登录。")
    start_session(request, response, db, user)
    return session_payload(db, user)


@router.post("/logout/", dependencies=[Depends(require_csrf)])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    revoke_session(request, db)
    db.commit()
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=request.app.state.settings.secure_cookies, samesite="lax"
    )
    set_csrf(request, response, "")
    return session_payload(db, None)
