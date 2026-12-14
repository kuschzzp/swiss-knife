"""每日个人额度和全站额度的管理 HTTP 入口。"""

from fastapi import APIRouter, Depends, Request

from app.admin.routes.dependencies import Db, mutation
from app.admin.schemas import PolicyInput, PolicySaveInput
from app.admin.services import policy as service
from app.auth.sessions import require_admin
from app.persistence.models import User

router = APIRouter()


@router.get("/policy/")
def read_policy(db: Db):
    """管理员读取唯一的站点配额策略，返回每日个人和全站普通用户额度。"""
    return service.read_policy(db=db)


@router.get("/policy/overview/")
def policy_overview(db: Db):
    return service.overview(db)


@router.post("/policy/preview/", dependencies=mutation)
def preview_policy(body: PolicyInput, request: Request, db: Db):
    return service.preview(body, db, request.app.state.settings.secret_key)


@router.put("/policy/", dependencies=mutation)
def write_policy(
    body: PolicySaveInput, request: Request, db: Db, actor: User = Depends(require_admin)
):
    """将验证过的新额度交给策略服务并返回保存结果；本接口不直接调整历史任务或已预留用量。"""
    return service.write_policy(
        body=body, db=db, actor=actor, secret=request.app.state.settings.secret_key
    )
