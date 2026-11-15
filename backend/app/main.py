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
from .schema import bootstrap_database
from .settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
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
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败。"
        return JSONResponse({"error": detail}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse({"error": "请检查提交的参数。"}, status_code=422)

    @app.exception_handler(JobRejected)
    async def rejected_job(_request: Request, exc: JobRejected):
        return JSONResponse({"error": str(exc)}, status_code=exc.status)

    @app.get("/healthz/")
    def health(request: Request):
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
    return app


app = create_app()
