"""显式的第三方 API 调试日志；只在 DEBUG 生成已脱敏、限长的请求和响应快照。

提示词和上游错误文本属于用户主动开启的调试内容。认证、会话、图片字节与
Base64 始终只记录脱敏标记或媒体元数据，不能借 DEBUG 打开 SDK 原始日志。
"""

import logging
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote, urlsplit, urlunsplit

LOGGER = logging.getLogger("app.providers.debug")
MAX_DEBUG_TEXT = 20_000
MAX_DEBUG_CHARACTERS = 65_536
MAX_DEBUG_DEPTH = 8
MAX_DEBUG_ITEMS = 40
_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{10,}|"
    r"AIza[A-Za-z0-9_-]{20,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b"
)
_AUTH = re.compile(r"\b(?:Bearer|Basic)\s+[^\s,;\"'<>]+", re.I)
_ASSIGNMENT = re.compile(
    r"""\b(authorization|proxy-authorization|x-api-key|x-goog-api-key|api[_-]?key|password|passwd|access[_-]?token|refresh[_-]?token|token|secret)["']?\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,;}\]]+)""",
    re.I,
)
_COOKIE = re.compile(r"\b(?:cookie|set-cookie)\s*[:=][^\r\n]+", re.I)
_URL = re.compile(r"\bhttps?://[^\s<>\"']+", re.I)
_ENCODED = re.compile(r"[A-Za-z0-9+/=_-]{256,}")
_ENCODED_FIELDS = {"b64_json", "base64", "base64_data", "image_bytes", "bytes_base64_encoded"}
_SECRET_FIELDS = {
    "api_key",
    "apikey",
    "x_api_key",
    "x_goog_api_key",
    "authorization",
    "proxy_authorization",
    "cookie",
    "set_cookie",
    "password",
    "passwd",
    "secret",
    "secret_key",
    "private_key",
    "access_token",
    "refresh_token",
    "token",
}


@dataclass(frozen=True)
class ProviderDebugPayload:
    """已通过专用策略处理的调试快照标记，不用于放开普通业务日志字段限制。"""

    value: object


def sanitize_provider_payload(
    payload: object, *, api_key: str = "", sensitive_values: tuple[str, ...] = ()
) -> object:
    """递归处理普通数据，不调用未知对象的 repr/model_dump/read，避免额外读取文件。"""
    secrets = tuple(value for value in (api_key, *sensitive_values) if value)
    remaining = MAX_DEBUG_CHARACTERS

    def text(value: str) -> str:
        nonlocal remaining
        for secret in secrets:
            value = value.replace(secret, "[已隐藏]").replace(quote(secret, safe=""), "[已隐藏]")
        value = _TOKEN.sub("[密钥已隐藏]", value)
        value = _AUTH.sub("[认证信息已隐藏]", value)
        value = _ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[已隐藏]", value)
        value = _COOKIE.sub("Cookie=[已隐藏]", value)

        def url(match):
            try:
                parsed = urlsplit(match.group())
                host = parsed.hostname or ""
                if ":" in host:
                    host = f"[{host}]"
                if parsed.port:
                    host += f":{parsed.port}"
                return urlunsplit(
                    (parsed.scheme, host, parsed.path, "[参数已隐藏]" if parsed.query else "", "")
                )
            except ValueError:
                return "[地址已隐藏]"

        value = _URL.sub(url, value)
        value = _ENCODED.sub("[编码数据已隐藏]", value)
        value = "".join(char if char.isprintable() else " " for char in value)
        limit = min(MAX_DEBUG_TEXT, max(0, remaining))
        remaining -= min(len(value), limit)
        return value if len(value) <= limit else value[:limit] + "…[已截断]"

    def walk(value, depth=0, field=""):
        if remaining <= 0:
            return "[调试内容已截断]"
        if depth > MAX_DEBUG_DEPTH:
            return "[嵌套内容已省略]"
        normalized = field.lower().replace("-", "_")
        if (
            normalized in _SECRET_FIELDS
            or normalized.startswith(("password_", "passwd_", "secret_"))
            or normalized.endswith(("_api_key", "_password", "_secret", "_token"))
        ):
            return "[已隐藏]"
        if isinstance(value, (bytes, bytearray, memoryview)):
            return {"kind": "binary", "bytes": len(value)}
        if (
            normalized in _ENCODED_FIELDS
            and isinstance(value, Mapping)
            and value.get("kind") in {"binary", "encoded_media", "data_uri"}
        ):
            # 格式化器会再次按应用主密钥脱敏；已生成的媒体摘要应保持可重复处理。
            return walk(
                {
                    key: child
                    for key, child in value.items()
                    if key in {"kind", "characters", "bytes"}
                },
                depth + 1,
            )
        if normalized in _ENCODED_FIELDS or (normalized == "data" and isinstance(value, str)):
            return (
                {"kind": "encoded_media", "characters": len(value)}
                if isinstance(value, str)
                else "[编码数据已隐藏]"
            )
        if isinstance(value, float):
            return value if math.isfinite(value) else None
        if value is None or isinstance(value, (bool, int)):
            return value
        if isinstance(value, str):
            if value.startswith("data:"):
                return {"kind": "data_uri", "characters": len(value)}
            if normalized in {
                "image",
                "images",
                "reference",
                "references",
            } and not value.startswith(("https://", "http://")):
                return {"kind": "encoded_media", "characters": len(value)}
            return text(value)
        if isinstance(value, Mapping):
            result = {}
            for key, child in list(value.items())[:MAX_DEBUG_ITEMS]:
                if isinstance(key, str):
                    result[text(key)[:120]] = walk(child, depth + 1, key)
            if len(value) > MAX_DEBUG_ITEMS:
                result["omitted_fields"] = len(value) - MAX_DEBUG_ITEMS
            return result
        if isinstance(value, (list, tuple)):
            result = [walk(child, depth + 1, field) for child in value[:MAX_DEBUG_ITEMS]]
            if len(value) > MAX_DEBUG_ITEMS:
                result.append({"omitted_items": len(value) - MAX_DEBUG_ITEMS})
            return result
        # 上传文件、流和SDK对象不触发隐式读取，只记录类型供定位适配器输入。
        return {"kind": type(value).__name__}

    return walk(payload)


def log_provider_request(
    protocol: str, operation: str, parameters: object, api_key: str = ""
) -> None:
    """请求前调用；INFO 下不构造快照，不影响正常生图的内存和日志量。"""
    if not LOGGER.isEnabledFor(logging.DEBUG):
        return
    from app.core.logging import log_event

    log_event(
        LOGGER,
        logging.DEBUG,
        "provider.request_details",
        "第三方API请求参数",
        protocol=protocol,
        operation=operation,
        parameters=ProviderDebugPayload(sanitize_provider_payload(parameters, api_key=api_key)),
    )


def log_provider_response(
    protocol: str,
    operation: str,
    response: object,
    status: int | None = None,
    api_key: str = "",
) -> None:
    """成功与错误响应均可调用；图片响应保留格式、大小与普通说明，不打印编码。"""
    if not LOGGER.isEnabledFor(logging.DEBUG):
        return
    from app.core.logging import log_event

    log_event(
        LOGGER,
        logging.DEBUG,
        "provider.response_details",
        "第三方API响应内容",
        protocol=protocol,
        operation=operation,
        upstream_status=status,
        result=ProviderDebugPayload(sanitize_provider_payload(response, api_key=api_key)),
    )
