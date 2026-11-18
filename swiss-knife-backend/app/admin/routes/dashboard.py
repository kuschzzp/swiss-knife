"""运营概览 HTTP 入口；统计的业务日期由概览服务统一定义。"""

from fastapi import APIRouter

from app.admin.routes.dependencies import Db
from app.admin.services import dashboard as service

router = APIRouter()


@router.get("/dashboard/")
def dashboard(db: Db):
    """管理员读取总数、当日运行状态和近七日统计；业务日期与统计口径统一由概览服务处理。"""
    return service.dashboard(db=db)
