"""当前用户的头像和密码用例；所有身份来自登录会话而非客户端账号字段。"""

import hmac
from pathlib import Path

from fastapi import HTTPException, Request, Response, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.avatars import remove_avatar, store_avatar
from app.auth.passwords import hash_password, password_matches
from app.auth.schemas import PasswordChange
from app.auth.sessions import start_session
from app.persistence.models import AuthSession, User


def locked_user(db: Session, user_id: int) -> User:
    """串行化同账号资料变更，并刷新认证阶段可能读到的旧字段。"""
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def replace_avatar(db: Session, user: User, root: Path, image: UploadFile | None) -> User:
    """先保存新图再提交引用；提交失败补偿新文件，成功后才删除旧文件。"""
    user = locked_user(db, user.id)
    previous = user.avatar_image
    filename = store_avatar(image, root, user.id) if image is not None else ""
    user.avatar_image = filename
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_avatar(root, user.id, filename)
        raise
    remove_avatar(root, user.id, previous)
    return user


def change_password(
    db: Session, user: User, body: PasswordChange, request: Request, response: Response
) -> User:
    """验证当前密码，原子更新哈希并撤销全部旧会话，成功后轮换当前Cookie。"""
    user = locked_user(db, user.id)
    if not user.is_active:
        raise HTTPException(401, "请先登录。")
    if not password_matches(user.password_hash, body.current_password):
        raise HTTPException(400, "当前密码不正确。")
    if not hmac.compare_digest(body.new_password.encode(), body.password_confirmation.encode()):
        raise HTTPException(400, "两次输入的新密码不一致。")
    if hmac.compare_digest(body.current_password.encode(), body.new_password.encode()):
        raise HTTPException(400, "新密码不能与当前密码相同。")
    try:
        new_hash = hash_password(body.new_password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    user.password_hash = new_hash
    user.must_change_password = False
    user.management_version += 1
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    start_session(request, response, db, user)
    return user
