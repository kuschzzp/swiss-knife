"""后台管理功能的稳定导出；主应用只依赖 router，不依赖具体管理页面。"""

from app.admin.routes import router

__all__ = ["router"]
