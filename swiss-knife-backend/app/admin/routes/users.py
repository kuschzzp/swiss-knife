"""用户管理 HTTP 边界，权限由后台路由统一控制，写操作另校验 CSRF。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.admin.routes.dependencies import Db, RecordId, mutation
from app.admin.schemas import UserQuotaInput, UserStatusInput, UserVersionInput
from app.admin.services import users as service
from app.auth.sessions import require_admin
from app.persistence.models import User

router = APIRouter()


@router.get("/users/")
def list_users(
    db: Db,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str, Query(max_length=150)] = "",
    status: Literal["active", "banned"] | None = None,
    quota: Literal["default", "custom"] | None = None,
    sort: Literal["newest", "usage"] = "newest",
):
    return service.list_users(db, page, q, status, quota, sort)


@router.get("/users/{user_id}/")
def user_detail(user_id: RecordId, db: Db):
    return service.user_detail(user_id, db)


@router.put("/users/{user_id}/status/", dependencies=mutation)
def user_status(
    user_id: RecordId, body: UserStatusInput, db: Db, actor: User = Depends(require_admin)
):
    return service.update_status(user_id, body, actor, db)


@router.post("/users/{user_id}/reset-password/", dependencies=mutation)
def reset_password(
    user_id: RecordId,
    body: UserVersionInput,
    response: Response,
    db: Db,
    actor: User = Depends(require_admin),
):
    response.headers["Cache-Control"] = "no-store"
    return service.reset_password(user_id, body, actor, db)


@router.put("/users/{user_id}/quota/", dependencies=mutation)
def user_quota(
    user_id: RecordId, body: UserQuotaInput, db: Db, actor: User = Depends(require_admin)
):
    return service.update_quota(user_id, body, actor, db)
