"""HTTP 控制台诊断：请求编号、响应状态、耗时与统一的异常记录。

使用原生 ASGI 中间件覆盖 Host 校验、验证失败和业务异常；不读取请求体，
不记录查询参数。请求编号由服务端生成，通过响应头交给浏览器对照排障。
"""

import asyncio
import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import log_context, log_event

LOGGER = logging.getLogger("app.http")


class RequestLoggingMiddleware:
    """按请求隔离上下文；正常健康检查仅 DEBUG，避免轮询淹没业务日志。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = perf_counter()
        status = 500
        response_started = False

        async def send_response(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status, response_started = message["status"], True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                if scope.get("path", "").startswith("/api/"):
                    headers["Cache-Control"] = "private, no-store"
            await send(message)

        def details() -> dict:
            # 使用匹配的路由模板，保留接口位置而不输出用户输入的查询/路径参数。
            route = getattr(scope.get("route"), "path", "[unmatched]")
            return {
                "method": scope.get("method", ""),
                "path": route,
                "status": status,
                "duration_ms": (perf_counter() - started) * 1000,
            }

        with log_context(request_id=request_id):
            try:
                await self.app(scope, receive, send_response)
            except asyncio.CancelledError:
                log_event(
                    LOGGER,
                    logging.WARNING,
                    "request.cancelled",
                    "请求已中断或服务正在停止",
                    **{**details(), "status": status if response_started else 499},
                    response_started=response_started,
                )
                raise
            except Exception:
                log_event(
                    LOGGER,
                    logging.ERROR,
                    "request.failed",
                    "请求处理异常",
                    exc_info=True,
                    **{**details(), "status": status if response_started else 500},
                    response_started=response_started,
                )
                # 保留 Starlette 的异常传播/事务补偿语义，由外层错误处理器生成500。
                raise
            else:
                level = (
                    logging.ERROR
                    if status >= 500
                    else (logging.WARNING if status >= 400 else logging.INFO)
                )
                if scope.get("path") == "/healthz/" and status < 400:
                    level = logging.DEBUG
                log_event(LOGGER, level, "request.completed", "请求完成", **details())
