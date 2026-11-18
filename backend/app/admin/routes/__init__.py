"""后台 HTTP 路由组合：统一管理员权限，各写接口另行校验 CSRF。"""

from fastapi import APIRouter, Depends

from ...auth import require_admin
from ...provider_presets import list_presets
from . import channels, dashboard, jobs, models, policy, templates

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)], tags=["admin"])
router.add_api_route("/channel-presets/", list_presets, methods=["GET"])
for module in (channels, models, templates, policy, dashboard, jobs):
    router.include_router(module.router)
