"""Web 应用的组合根：装配生命周期、基础中间件、异常映射与业务路由。

业务模块不应反向导入本文件。数据库引擎和会话工厂只在应用生命周期中
初始化，并在退出时释放；模块级 app 仅作为 Uvicorn 标准启动入口。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import admin, auth, image_ops, public, template_assets
from .db import build_engine, build_session_factory
from .jobs import JobRejected
from .library import admin_router as library_admin_router
from .library import router as library_router
from .schema import bootstrap_database
from .settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """装配独立应用实例，允许测试注入隔离 Settings，不在模块导入时连接数据库。"""
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """启动时校验配置、迁移数据库，结束时释放引擎；初始化失败也必须关闭连接池。"""
        settings.validate_runtime()
        engine = build_engine(settings.database_url)
        try:
            bootstrap_database(engine, settings)
            app.state.session_factory = build_session_factory(engine)
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="折光", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_names, www_redirect=False)

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        """禁止浏览器猜测内容类型，并阻止包含身份或私有图片的 API 响应被共享缓存。"""
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        """把框架和业务的 HTTP 异常映射为统一 error 字段，保留正确状态码与响应头。"""
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败。"
        return JSONResponse({"error": detail}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        """避免把原始表单与内部验证细节回显给客户端，统一提示输入参数错误。"""
        return JSONResponse({"error": "请检查提交的参数。"}, status_code=422)

    @app.exception_handler(JobRejected)
    async def rejected_job(_request: Request, exc: JobRejected):
        """把提交用例的业务异常转换成 HTTP 错误，保持生成模块无需依赖 FastAPI。"""
        return JSONResponse({"error": str(exc)}, status_code=exc.status)

    @app.get("/healthz/")
    def health(request: Request):
        """主动执行轻量数据库查询，避免只检查进程存活却忽略数据库不可用。"""
        try:
            with request.app.state.session_factory() as db:
                db.execute(text("SELECT 1"))
        except DBAPIError:
            return JSONResponse({"error": "数据库暂不可用。"}, status_code=503)
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(public.router)
    app.include_router(template_assets.router)
    app.include_router(image_ops.router)
    app.include_router(admin.router)
    app.include_router(library_router)
    app.include_router(library_admin_router)
    return app


app = create_app()
