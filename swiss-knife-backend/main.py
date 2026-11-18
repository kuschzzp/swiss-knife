"""后端 Web 启动入口：在 PyCharm 运行本文件，或在本目录执行 python main.py。

首次开发可执行 --init-env 创建仅保存在本机的配置。生成任务由旁边的
run_worker.py 独立处理。本文件统一提供 Web 应用工厂和命令行启动，不在导入时
连接数据库；开发重载子进程和隔离测试都使用同一个 create_app 工厂。
"""

import argparse
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import admin
from app.auth import routes as auth
from app.core.settings import Settings
from app.generation import routes as public
from app.generation.contracts import JobRejected
from app.library import admin_router as library_admin_router
from app.library import router as library_router
from app.media import routes as image_ops
from app.media import template_assets
from app.persistence.database import build_engine, build_session_factory
from app.persistence.schema import bootstrap_database

BACKEND_DIRECTORY = Path(__file__).resolve().parent
PROJECT_DIRECTORY = BACKEND_DIRECTORY.parent


def create_app(settings: Settings | None = None) -> FastAPI:
    """装配 Web 应用，供 Uvicorn 工厂模式与测试共用；数据库只在生命周期内连接。"""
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


def initialize_environment(destination: Path = PROJECT_DIRECTORY / ".env") -> None:
    """生成可直接本地开发的私有配置，保留现有配置、避免默认共享密码。

    文件用独占创建和 0600 权限写入，已存在时拒绝覆盖。这里仅创建配置；
    数据库与初始管理员仍由应用现有生命周期统一初始化。
    """
    from cryptography.fernet import Fernet

    template = (PROJECT_DIRECTORY / ".env.example").read_text(encoding="utf-8")
    values = {
        "DATABASE_URL": "sqlite:///./studio.sqlite3",
        "STUDIO_SECRET_KEY": secrets.token_urlsafe(48),
        "STUDIO_CHANNEL_KEY": Fernet.generate_key().decode(),
        "STUDIO_ADMIN_USERNAME": "studio-admin",
        "STUDIO_ADMIN_PASSWORD": secrets.token_urlsafe(18),
    }
    for key, value in values.items():
        template = re.sub(rf"^{key}=.*$", f"{key}={value}", template, flags=re.MULTILINE)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(template)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def main() -> None:
    """解析本地启动参数，固定工作目录后交给 Uvicorn 管理应用生命周期。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    parser.add_argument("--port", default=8000, type=int, help="HTTP端口，默认8000")
    parser.add_argument("--reload", action="store_true", help="开发时监听代码变化并重启")
    parser.add_argument("--init-env", action="store_true", help="首次创建本机.env，不启动服务")
    options = parser.parse_args()
    if options.init_env:
        try:
            initialize_environment()
        except FileExistsError:
            parser.error("根目录.env已存在，已保留原配置；如需调整请直接编辑该文件。")
        print("已创建根目录.env。初始管理员账号与随机密码请在本机.env中查看。")
        print("现在可以在后端目录运行 main.py 启动Web，再运行 run_worker.py。")
        return
    if not 1 <= options.port <= 65535:
        parser.error("端口必须在1到65535之间。")

    # Web与Worker从同一工作目录解析相对SQLite路径，避免连到两个不同数据库。
    os.chdir(BACKEND_DIRECTORY)
    import uvicorn

    try:
        Settings().validate_runtime()
    except RuntimeError as error:
        parser.error(f"启动配置未准备好：{error}。首次使用可执行 --init-env。")
    uvicorn.run(
        "main:create_app",
        factory=True,
        app_dir=str(BACKEND_DIRECTORY),
        host=options.host,
        port=options.port,
        reload=options.reload,
        reload_dirs=[str(BACKEND_DIRECTORY)] if options.reload else None,
    )


if __name__ == "__main__":
    main()
