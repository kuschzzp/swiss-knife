"""HTTP composition. Every admin endpoint inherits authorization."""
from fastapi import APIRouter, Depends
from ...auth import require_admin
from ...provider_presets import list_presets
from . import channels, models, templates, policy, dashboard, jobs

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)], tags=["admin"])
router.add_api_route("/channel-presets/", list_presets, methods=["GET"])
for module in (channels, models, templates, policy, dashboard, jobs):
    router.include_router(module.router)
