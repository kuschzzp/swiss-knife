"""后端 Web 启动入口：在 PyCharm 运行本文件，或在本目录执行 python main.py。

首次本地启动会自动创建缺失的 .env，--init-env 可单独生成配置。生成任务由旁边的
run_worker.py 独立处理。本文件统一提供 Web 应用工厂和命令行启动，不在导入时
连接数据库；开发重载子进程和隔离测试都使用同一个 create_app 工厂。
"""

import argparse
import logging
import os
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import admin
from app.auth import routes as auth
from app.core.bootstrap import prepare_runtime
from app.core.configuration import configuration_error_fields
from app.core.environment import initialize_environment
from app.core.logging import configure_logging, log_event
from app.core.paths import BACKEND_DIRECTORY
from app.core.request_logging import RequestLoggingMiddleware
from app.core.settings import Settings
from app.generation import routes as public
from app.generation.contracts import JobRejected
from app.generation.maintenance import monitor_job_timeouts
from app.library import admin_router as library_admin_router
from app.library import router as library_router
from app.media import routes as image_ops
from app.media import template_assets
from app.persistence.database import build_engine, build_session_factory
from app.persistence.schema import bootstrap_database
from app.redemption.routes import router as redemption_router

LOGGER = logging.getLogger("app.web")


def create_app(settings: Settings | None = None) -> FastAPI:
    """装配 Web 应用，供 Uvicorn 工厂模式与测试共用；数据库只在生命周期内连接。"""
    try:
        settings = settings if settings is not None else Settings()
    except Exception as error:
        log_event(
            LOGGER,
            logging.ERROR,
            "config.invalid",
            "Web 工厂无法读取运行配置",
            exc_info=True,
            **configuration_error_fields(error),
        )
        # 重载子进程也会重新读.env；禁止未捕获ValidationError直接回显原始配置值。
        raise RuntimeError("运行配置无效，请检查根目录.env和config.invalid日志事件。") from None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """启动时校验配置、迁移数据库，结束时释放引擎；初始化失败也必须关闭连接池。"""
        started = perf_counter()
        engine = None
        log_event(LOGGER, logging.INFO, "web.starting", "Web 正在初始化数据库与内置数据")
        try:
            settings.validate_runtime()
            engine = build_engine(settings.database_url, settings.database_type)
            bootstrap_database(engine, settings)
            app.state.session_factory = build_session_factory(engine)
            log_event(
                LOGGER,
                logging.INFO,
                "web.ready",
                "Web 初始化完成，可以接收请求",
                database_backend=engine.dialect.name,
                media_root=settings.media_root,
                duration_ms=(perf_counter() - started) * 1000,
            )
            async with monitor_job_timeouts(app.state.session_factory, settings):
                yield
        except Exception as error:
            log_event(
                LOGGER,
                logging.ERROR,
                "web.lifecycle_failed",
                "Web 初始化或运行生命周期失败",
                exc_info=True,
                duration_ms=(perf_counter() - started) * 1000,
                **configuration_error_fields(error),
            )
            raise
        finally:
            if engine is not None:
                engine.dispose()
            log_event(LOGGER, logging.INFO, "web.stopped", "Web 已释放数据库连接并停止")

    app = FastAPI(title="折光", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_names, www_redirect=False)

    # 放在 Host 中间件外层，让拒绝请求也有编号、状态和耗时；响应头统一在这里补齐。
    app.add_middleware(RequestLoggingMiddleware)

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

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, _exc: Exception):
        """框架最外层生成安全500响应；保留原异常传播并补齐与控制台对应的请求编号。"""
        headers = {
            "X-Request-ID": getattr(request.state, "request_id", ""),
            "X-Content-Type-Options": "nosniff",
        }
        if request.url.path.startswith("/api/"):
            headers["Cache-Control"] = "private, no-store"
        return JSONResponse(
            {"error": "服务暂时异常，请稍后重试。"}, status_code=500, headers=headers
        )

    @app.get("/healthz/")
    def health(request: Request):
        """主动执行轻量数据库查询，避免只检查进程存活却忽略数据库不可用。"""
        try:
            with request.app.state.session_factory() as db:
                db.execute(text("SELECT 1"))
        except DBAPIError:
            log_event(
                LOGGER,
                logging.ERROR,
                "database.health_failed",
                "健康检查发现数据库不可用",
                exc_info=True,
            )
            return JSONResponse({"error": "数据库暂不可用。"}, status_code=503)
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(public.router)
    app.include_router(template_assets.router)
    app.include_router(image_ops.router)
    app.include_router(admin.router)
    app.include_router(redemption_router)
    app.include_router(library_router)
    app.include_router(library_admin_router)
    return app


def main() -> None:
    """解析本地启动参数，固定工作目录后交给 Uvicorn 管理应用生命周期。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    parser.add_argument("--port", default=8000, type=int, help="HTTP端口，默认8000")
    parser.add_argument("--reload", action="store_true", help="开发时监听代码变化并重启")
    parser.add_argument("--init-env", action="store_true", help="可选：仅创建本机.env，不启动服务")
    options = parser.parse_args()
    if options.init_env:
        configure_logging(service="web")
        try:
            initialize_environment()
        except FileExistsError:
            parser.error("根目录.env已存在，已保留原配置；如需调整请直接编辑该文件。")
        except Exception:
            log_event(
                LOGGER, logging.ERROR, "config.create_failed", "无法创建本机配置文件", exc_info=True
            )
            raise SystemExit(1) from None
        log_event(
            LOGGER,
            logging.INFO,
            "config.created",
            "已创建根目录.env，管理员账号与随机密码请在本机该文件中查看；接下来启动Web和Worker",
        )
        return
    if not 1 <= options.port <= 65535:
        parser.error("端口必须在1到65535之间。")

    # Web与Worker从同一工作目录解析相对SQLite路径，避免连到两个不同数据库。
    os.chdir(BACKEND_DIRECTORY)
    import uvicorn

    settings, config = prepare_runtime("web")
    log_event(
        LOGGER,
        logging.INFO,
        "web.launching",
        "准备启动 Web 监听",
        host=options.host,
        port=options.port,
        reload=options.reload,
        working_directory=BACKEND_DIRECTORY,
    )
    uvicorn.run(
        "main:create_app",
        factory=True,
        log_config=config,
        access_log=False,
        app_dir=str(BACKEND_DIRECTORY),
        host=options.host,
        port=options.port,
        reload=options.reload,
        reload_dirs=[str(BACKEND_DIRECTORY)] if options.reload else None,
    )


if __name__ == "__main__":
    main()
