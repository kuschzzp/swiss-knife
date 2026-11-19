"""官方SDK共用边界：禁重试、可取消总预算、有界响应和保留上游错误正文。

SDK负责协议序列化与认证；本模块仅限制传输资源及统一异常，不再手写生图HTTP请求。
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic

import httpx2 as httpx
from google import genai
from google.genai import errors as google_errors
from google.genai import types
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from app.core.logging import log_event
from app.core.provider_logging import log_provider_request, log_provider_response
from app.providers.deadlines import run_before_deadline
from app.providers.errors import describe_upstream_error, plain_error_body
from app.providers.transport import MAX_JSON_BYTES, _http_url
from app.providers.types import ProviderError, ProviderUncertain

LOGGER = logging.getLogger(__name__)
MAX_ERROR_BYTES = 16 * 1024


def _make_transport() -> httpx.AsyncBaseTransport:
    """唯一的离线测试替换点；保持真实SDK和HTTP客户端参与协议序列化。"""
    return httpx.AsyncHTTPTransport(retries=0)


@dataclass
class ResponseState:
    """单次SDK操作的实际响应快照；目录分页共享字节预算。"""

    remaining: int
    status: int | None = None
    payload: object = None


class LimitedResponseStream(httpx.AsyncByteStream):
    """在SDK读取响应之前逐块限流，不能先无限aread再检查长度。"""

    def __init__(self, stream, maximum: int, deadline: float):
        self.stream, self.maximum, self.deadline = stream, maximum, deadline

    async def __aiter__(self):
        size = 0
        async for chunk in self.stream:
            size += len(chunk)
            if monotonic() >= self.deadline:
                raise TimeoutError("SDK response deadline exceeded")
            if size > self.maximum:
                raise ValueError("SDK response exceeds byte limit")
            yield chunk

    async def aclose(self):
        await self.stream.aclose()


def _logical_error(payload: object) -> bool:
    return isinstance(payload, str) or bool(
        isinstance(payload, dict)
        and (
            payload.get("error")
            or (
                not payload.get("data")
                and not payload.get("candidates")
                and any(payload.get(field) for field in ("message", "msg", "detail"))
            )
        )
    )


def _raise_status_error(state: ResponseState, key: str, protocol: str, operation: str) -> None:
    status = state.status or 0
    error = state.payload.get("error") if isinstance(state.payload, dict) else None
    no_auth = isinstance(error, dict) and str(error.get("message", "")).startswith(
        "auth_not_found: no auth available (providers="
    )
    cls = (
        ProviderUncertain
        if (status in {408, 499} or status >= 500) and not no_auth
        else ProviderError
    )
    reason = (
        "auth_not_found"
        if no_auth
        else "authentication_failed"
        if status in {401, 403}
        else "rate_limited"
        if status == 429
        else "upstream_timeout"
        if status in {408, 499}
        else "upstream_server_error"
        if status >= 500
        else "request_rejected"
    )
    log_event(
        LOGGER,
        logging.WARNING,
        "provider.http_failed",
        "生图上游请求失败",
        protocol=protocol,
        operation=operation,
        upstream_status=state.status,
        reason=reason,
        uncertain=cls is ProviderUncertain,
    )
    raise cls(describe_upstream_error(state.payload, status=state.status, api_key=key)) from None


def call_sdk[T](
    protocol: str,
    operation: str,
    base_url: str,
    api_key: str,
    parameters: object,
    action: Callable[[object, ResponseState], Awaitable[T]],
    *,
    deadline: float,
    maximum: int = MAX_JSON_BYTES,
    catalog: bool = False,
) -> T:
    """创建、使用、关闭一次官方异步客户端；绝对截止时间覆盖DNS与所有响应心跳。"""
    try:
        url = _http_url(base_url)
        if (
            url.query
            or url.fragment
            or not api_key
            or not api_key.isascii()
            or not api_key.isprintable()
        ):
            raise ValueError("Invalid channel configuration")
    except (ValueError, TypeError):
        raise ProviderError("生图渠道的地址或密钥格式无效。") from None

    state = ResponseState(remaining=maximum)
    timeout = httpx.Timeout(
        connect=5 if catalog else 10, read=15 if catalog else 120, write=30, pool=5
    )
    log_provider_request(protocol, operation, parameters, api_key=api_key)

    async def request_hook(request):
        # Google按HttpOptions构造的标量超时不能覆盖本地120秒read-idle策略。
        request.extensions["timeout"] = timeout.as_dict()

    async def response_hook(response):
        state.status = response.status_code
        state.payload = None
        maximum_bytes = (
            state.remaining if response.is_success else min(state.remaining, MAX_ERROR_BYTES)
        )
        encoding = response.headers.get("content-encoding", "identity").lower()
        declared = response.headers.get("content-length")
        if encoding != "identity" or (declared and int(declared) > maximum_bytes):
            await response.aclose()
            raise ValueError("SDK response exceeds transport limits")
        response.stream = LimitedResponseStream(response.stream, maximum_bytes, deadline)
        try:
            # 错误正文只额外等待5秒，已知HTTP错误不能长时间占用生成任务。
            async with asyncio.timeout(None if response.is_success else 5):
                data = await response.aread()
        finally:
            await response.aclose()
        if len(data) > maximum_bytes:
            raise ValueError("SDK response exceeds byte limit")
        state.remaining -= len(data)
        try:
            state.payload = json.loads(data)
        except (ValueError, RecursionError):
            state.payload = plain_error_body(data)
        log_provider_response(
            protocol, operation, state.payload, status=state.status, api_key=api_key
        )

    async def invoke():
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
            transport=_make_transport(),
            event_hooks={"request": [request_hook], "response": [response_hook]},
            headers={"Accept-Encoding": "identity"},
        ) as http_client:
            if protocol == "openai":
                async with AsyncOpenAI(
                    api_key=api_key,
                    base_url=base_url.rstrip("/"),
                    max_retries=0,
                    timeout=timeout,
                    http_client=http_client,
                    default_headers={"Accept-Encoding": "identity"},
                ) as client:
                    result = await action(client, state)
            else:
                with genai.Client(
                    api_key=api_key,
                    vertexai=False,
                    http_options=types.HttpOptions(
                        base_url=base_url.rstrip("/"),
                        base_url_resource_scope=types.ResourceScope.COLLECTION,
                        api_version="v1beta",
                        headers={"Accept-Encoding": "identity"},
                        httpx_async_client=http_client,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                ) as client:
                    try:
                        result = await action(client.aio, state)
                    finally:
                        await client.aio.aclose()
            if _logical_error(state.payload):
                log_event(
                    LOGGER,
                    logging.WARNING,
                    "provider.http_failed",
                    "上游在成功状态中返回生成错误",
                    protocol=protocol,
                    operation=operation,
                    upstream_status=state.status,
                    reason="upstream_error_payload",
                    uncertain=True,
                )
                raise ProviderUncertain(
                    describe_upstream_error(state.payload, status=state.status, api_key=api_key)
                )
            return result

    try:
        return run_before_deadline(invoke, deadline)
    except ProviderError:
        if state.status is not None and state.status < 400 and _logical_error(state.payload):
            raise ProviderUncertain(
                describe_upstream_error(state.payload, status=state.status, api_key=api_key)
            ) from None
        raise
    except Exception as exc:
        if state.status is not None and state.status >= 400:
            _raise_status_error(state, api_key, protocol, operation)
        # HTTP200错误有时会先触发SDK类型解析失败，原始响应快照仍可恢复真实原因。
        if state.status is not None and state.status < 400 and _logical_error(state.payload):
            log_event(
                LOGGER,
                logging.WARNING,
                "provider.http_failed",
                "上游在成功状态中返回生成错误",
                protocol=protocol,
                operation=operation,
                upstream_status=state.status,
                reason="upstream_error_payload",
                uncertain=True,
            )
            raise ProviderUncertain(
                describe_upstream_error(state.payload, status=state.status, api_key=api_key)
            ) from None
        if isinstance(exc, (APIStatusError, google_errors.APIError)):
            _raise_status_error(state, api_key, protocol, operation)
        chain = exc
        visited = set()
        causes = []
        while chain is not None and id(chain) not in visited:
            visited.add(id(chain))
            causes.append(chain)
            chain = chain.__cause__ or chain.__context__
        # SDK将连接超时统一包装为APITimeoutError，必须优先按底层原因区分是否已发送。
        for chain in reversed(causes):
            if isinstance(chain, ProviderError):
                raise chain from None
            if isinstance(
                chain, (TimeoutError, APITimeoutError, httpx.ReadTimeout, httpx.WriteTimeout)
            ):
                reason, message, cls = (
                    "generation_timeout",
                    "生成超时，未收到图片，请点击重新生成。",
                    ProviderUncertain,
                )
                break
            if isinstance(chain, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
                reason, message, cls = (
                    "connection_failed",
                    "无法连接生图渠道，请稍后重试。",
                    ProviderError,
                )
                break
        else:
            reason, message, cls = (
                "response_interrupted",
                "生图失败：读取上游响应时中断或格式不正确，请点击重新生成。",
                ProviderUncertain,
            )
        if (
            isinstance(exc, APIConnectionError)
            and state.status is None
            and reason == "response_interrupted"
        ):
            reason, message, cls = (
                "connection_failed",
                "无法连接生图渠道，请稍后重试。",
                ProviderError,
            )
        log_event(
            LOGGER,
            logging.WARNING,
            "provider.http_failed",
            "官方SDK请求未完成",
            protocol=protocol,
            operation=operation,
            upstream_status=state.status,
            reason=reason,
            uncertain=cls is ProviderUncertain,
        )
        raise cls(message) from None
