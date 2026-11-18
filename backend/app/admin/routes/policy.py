"""每日个人额度和全站额度的管理 HTTP 入口。"""

from fastapi import APIRouter

from ..schemas import PolicyInput
from ..services import policy as service
from .dependencies import Db, mutation

router = APIRouter()


@router.get("/policy/")
def read_policy(db: Db):
    """管理员读取唯一的站点配额策略，返回每日个人和全站普通用户额度。"""
    return service.read_policy(db=db)


@router.put("/policy/", dependencies=mutation)
def write_policy(body: PolicyInput, db: Db):
    """将验证过的新额度交给策略服务并返回保存结果；本接口不直接调整历史任务或已预留用量。"""
    return service.write_policy(body=body, db=db)
