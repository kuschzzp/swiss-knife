"""为一次生成共享绝对截止时间；网络等待可取消，心跳不能延长总预算。"""

import asyncio
import socket
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from time import monotonic

import anyio

from app.core.timeouts import DEFAULT_JOB_TIMEOUT_SECONDS

_deadline: ContextVar[float | None] = ContextVar("generation_deadline", default=None)


class DeadlineEventLoop(asyncio.SelectorEventLoop):
    """避免系统 DNS 解析拖住事件循环的关闭，让 HTTP 取消能及时返回 Worker。"""

    async def getaddrinfo(self, host, port, *, family=0, type=0, proto=0, flags=0):
        # asyncio 默认线程池会在 Runner 退出时等待 DNS；系统调用本身不可强行终止。
        # AnyIO 的守护线程只解析域名、不发送 HTTP；取消后丢弃其迟到结果，不等待解析收尾。
        resolve = partial(
            socket.getaddrinfo, host, port, family=family, type=type, proto=proto, flags=flags
        )
        return await anyio.to_thread.run_sync(resolve, abandon_on_cancel=True)


@contextmanager
def generation_deadline(timeout_seconds: float):
    """所有协议共用一份预算，后续下载图片不会重新获得完整等待时间。"""
    token = _deadline.set(monotonic() + timeout_seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def current_deadline() -> float:
    """适配器独立调用时也有上限；正常任务由 registry 绑定统一截止时间。"""
    return _deadline.get() or monotonic() + DEFAULT_JOB_TIMEOUT_SECONDS


def run_before_deadline[T](operation: Callable[[], Awaitable[T]], deadline: float) -> T:
    """在同步 Worker 边界运行可取消 I/O，超时关闭 HTTP 连接并结束本次等待。"""

    async def bounded() -> T:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Generation deadline exceeded")
        async with asyncio.timeout(remaining):
            return await operation()

    with asyncio.Runner(loop_factory=DeadlineEventLoop) as runner:
        return runner.run(bounded())
