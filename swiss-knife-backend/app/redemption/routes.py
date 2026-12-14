"""兑换码 HTTP 边界；管理与当前用户权限分别声明，写请求验证 CSRF。"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.admin.routes.dependencies import Db
from app.auth.service import allow_auth_attempt
from app.auth.sessions import require_admin, require_csrf, require_user
from app.persistence.models import User
from app.redemption import admin, service
from app.redemption.schemas import BatchInput, RedeemInput

router = APIRouter(prefix="/api")
Admin = Annotated[User, Depends(require_admin)]
Member = Annotated[User, Depends(require_user)]


@router.get("/admin/redemption-codes/")
def list_codes(
    db: Db,
    actor: Admin,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str, Query(max_length=200)] = "",
    status: Literal["available", "redeemed", "expired", "revoked"] | None = None,
):
    return admin.list_codes(db, page, q, status)


@router.post("/admin/redemption-batches/", status_code=201, dependencies=[Depends(require_csrf)])
def create_batch(body: BatchInput, db: Db, actor: Admin, request: Request):
    return admin.create_batch(db, actor, body, request.app.state.settings.channel_key)


@router.get("/admin/redemption-batches/{batch_id}/delivery/")
def batch_delivery(batch_id: UUID, db: Db, actor: Admin, request: Request):
    return admin.batch_delivery(db, batch_id, request.app.state.settings.channel_key)


@router.get("/admin/redemption-codes/{code_id}/delivery/")
def code_delivery(code_id: UUID, db: Db, actor: Admin, request: Request):
    return admin.code_delivery(db, code_id, request.app.state.settings.channel_key)


@router.post("/admin/redemption-codes/{code_id}/revoke/", dependencies=[Depends(require_csrf)])
def revoke(code_id: UUID, db: Db, actor: Admin):
    return admin.revoke(db, actor, code_id)


@router.get("/profile/credits/")
def entries(db: Db, user: Member, page: Annotated[int, Query(ge=1, le=10000)] = 1):
    return service.entries(db, user, page)


@router.post("/profile/redeem/", dependencies=[Depends(require_csrf)])
def redeem(body: RedeemInput, db: Db, user: Member, request: Request):
    allow_auth_attempt(request, db, "redeem-source", 120)
    allow_auth_attempt(request, db, "redeem-account", 30, subject=str(user.id))
    return service.redeem(db, user, body.code.get_secret_value())
