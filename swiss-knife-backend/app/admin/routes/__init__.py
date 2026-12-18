"""后台 HTTP 路由组合：统一管理员权限，各写接口另行校验 CSRF。"""

from fastapi import APIRouter, Depends

from app.admin.routes import channels, dashboard, jobs, models, policy, system, templates, users
from app.auth.sessions import require_admin
from app.providers.protocols import list_protocols

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)], tags=["admin"])
router.add_api_route("/channel-protocols/", list_protocols, methods=["GET"])
for module in (channels, models, templates, policy, system, dashboard, jobs, users):
    router.include_router(module.router)
