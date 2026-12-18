"""认证HTTP路由：签发验证码、登录、注册和退出；复用统一认证与会话服务。"""

import hmac

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import profile
from app.auth.avatars import avatar_path
from app.auth.challenges import consume_challenge, issue_challenge
from app.auth.passwords import hash_password, normalize_username
from app.auth.schemas import LoginCredentials, PasswordChange, RegistrationCredentials
from app.auth.service import allow_auth_attempt, authenticate_user
from app.auth.sessions import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    current_user,
    require_csrf,
    require_password_user,
    require_user,
    revoke_session,
    session_payload,
    session_token,
    set_csrf,
    start_session,
    valid_csrf,
)
from app.core.system_config import captcha_enabled
from app.persistence.database import get_db
from app.persistence.models import User

router = APIRouter(prefix="/api")


@router.post("/profile/avatar/", dependencies=[Depends(require_csrf)])
def update_avatar(
    request: Request,
    image: UploadFile = File(...),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """头像仅写入当前账号，校验并重编码后返回最新会话信息。"""
    return session_payload(
        db, profile.replace_avatar(db, user, request.app.state.settings.media_root, image)
    )


@router.delete("/profile/avatar/", dependencies=[Depends(require_csrf)])
def reset_avatar(
    request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)
):
    """移除当前头像，前端回退到系统默认图片。"""
    return session_payload(
        db, profile.replace_avatar(db, user, request.app.state.settings.media_root, None)
    )


@router.get("/profile/avatar/{filename}/")
def read_avatar(filename: str, request: Request, user: User = Depends(require_user)):
    """只读取本人当前版本，不能枚举他人头像或任意服务器文件。"""
    path = avatar_path(request.app.state.settings.media_root, user.id, filename)
    if filename != user.avatar_image or path is None or not path.is_file():
        raise HTTPException(404, "头像不存在。")
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/profile/password/", dependencies=[Depends(require_csrf)])
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user: User = Depends(require_password_user),
    db: Session = Depends(get_db),
):
    """当前密码校验后更新密码并轮换会话，其他设备需重新登录。"""
    allow_auth_attempt(request, db, "password-change", 10)
    return session_payload(db, profile.change_password(db, user, body, request, response))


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
    if captcha_enabled(db, registration=True):
        if not credentials.captcha_id or not credentials.captcha_answer:
            raise HTTPException(422, "请填写图形验证码。")
        consume_challenge(request, db, credentials.captcha_id, credentials.captcha_answer)
    try:
        username = normalize_username(credentials.username)
        username_key = username.casefold()
        if username_key == normalize_username(request.app.state.settings.admin_username).casefold():
            raise ValueError("这个用户名已被使用。")
        password_hash = hash_password(credentials.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    # 与规则影响预览/保存串行化，防止预览人数在提交时无声变化。
    from app.generation.quota import lock_policy

    policy = lock_policy(db)
    policy.version += 1
    user = User(username=username, username_key=username_key, password_hash=password_hash)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "这个用户名已被使用。") from exc
    start_session(request, response, db, user)
    return session_payload(db, user)


@router.post("/login/", dependencies=[Depends(require_csrf)])
def login(
    credentials: LoginCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """普通用户登录入口；权限角色由已验证的数据库账号决定。"""
    allow_auth_attempt(request, db, "login", 30)
    if captcha_enabled(db):
        if not credentials.captcha_id or not credentials.captcha_answer:
            raise HTTPException(422, "请填写图形验证码。")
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
    if captcha_enabled(db):
        if not credentials.captcha_id or not credentials.captcha_answer:
            raise HTTPException(422, "请填写图形验证码。")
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
