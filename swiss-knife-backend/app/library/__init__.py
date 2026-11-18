"""灵感与个人素材功能入口；与七天生成记录清理解耦。"""

from app.library.routes import admin_router, router

__all__ = ["router", "admin_router"]
