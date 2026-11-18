"""素材路由组合入口，保留主应用使用的两个稳定 Router。"""

from fastapi import APIRouter, Depends

from app.auth.sessions import require_admin
from app.library.routes import admin, assets, catalog, recipes

router = APIRouter(prefix="/api/library", tags=["library"])
for module in (catalog, assets, recipes):
    router.include_router(module.router)

# 管理员身份在路由组统一校验，子路由仍为每次写入声明 CSRF。
admin_router = APIRouter(
    prefix="/api/admin/library",
    tags=["admin-library"],
    dependencies=[Depends(require_admin)],
)
admin_router.include_router(admin.router)

__all__ = ["router", "admin_router"]
