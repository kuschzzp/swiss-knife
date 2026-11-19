"""上游可展示错误：保留错误码与说明，排除密钥、认证头和大段图片数据。"""

import html
import re
from urllib.parse import quote, urlsplit, urlunsplit

MAX_DISPLAY_ERROR = 500
_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{20,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b"
)
_AUTH = re.compile(r"\b(?:Bearer|Basic)\s+[^\s,;\"'<>]+", re.I)
_ASSIGNMENT = re.compile(
    r"""\b(authorization|proxy-authorization|x-api-key|x-goog-api-key|api[_-]?key|password|passwd|token|secret)["']?\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,;}\]]+)""",
    re.I,
)
_COOKIE = re.compile(r"\b(?:set-cookie|cookie)\s*[:=][^\r\n]+", re.I)
_URL = re.compile(r"https?://[^\s<>\"']+", re.I)


def sanitize_error_text(value: str, *, api_key: str = "") -> str:
    """先替换完整密钥再限制长度，防止截断后露出半截凭据。仅作为文本展示。"""
    if api_key:
        for secret in {api_key, quote(api_key, safe="")}:
            value = value.replace(secret, "[密钥已隐藏]")
    value = _TOKEN.sub("[密钥已隐藏]", value)
    value = _AUTH.sub("[认证信息已隐藏]", value)
    value = _ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[已隐藏]", value)
    value = _COOKIE.sub("Cookie=[已隐藏]", value)

    def public_url(match):
        try:
            url = urlsplit(match.group())
            host = url.hostname or ""
            if ":" in host:
                host = f"[{host}]"
            if url.port:
                host += f":{url.port}"
            return urlunsplit((url.scheme, host, url.path, "[参数已隐藏]" if url.query else "", ""))
        except ValueError:
            return "[地址已隐藏]"

    value = _URL.sub(public_url, value)
    value = re.sub(r"[A-Za-z0-9+/=_-]{256,}", "[编码数据已隐藏]", value)
    value = "".join(char if char.isprintable() else " " for char in value)
    return " ".join(value.split())


def error_description(payload: object) -> str:
    """只提取约定错误字段，不将请求体、全部响应对象或头信息序列化给用户。"""
    fragments: list[str] = []

    def collect(value, depth=0):
        if depth > 4:
            return
        if isinstance(value, str):
            if value.strip() and value.strip() not in fragments:
                fragments.append(value.strip())
        elif isinstance(value, dict):
            # 错误码优先保留，长描述被限长时仍能定位上游错误类型。
            for field in (
                "code",
                "status",
                "type",
                "message",
                "msg",
                "detail",
                "description",
                "error_description",
                "error",
                "reason",
                "param",
            ):
                candidate = value.get(field)
                if isinstance(candidate, (str, dict, list)):
                    collect(candidate, depth + 1)
                elif field == "code" and isinstance(candidate, int):
                    collect(str(candidate), depth + 1)
        elif isinstance(value, list):
            for entry in value[:6]:
                collect(entry, depth + 1)

    if isinstance(payload, dict) and payload.get("error"):
        collect(payload["error"])
    else:
        collect(payload)
    return " · ".join(fragments)


def plain_error_body(content: bytes) -> str:
    """非JSON错误页保留可读文字；脚本与样式不会成为失败描述。"""
    value = content.decode("utf-8", errors="replace")
    if value.lstrip().startswith("<"):
        value = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", value, flags=re.I | re.S)
        value = re.sub(r"<[^>]+>", " ", value)
    return html.unescape(value)


def describe_upstream_error(
    payload: object, *, status: int | None = None, api_key: str = "", fallback: str = ""
) -> str:
    """格式化存入任务的错误；HTTP状态、上游码、正文分别保留，最多500字符。"""
    detail = sanitize_error_text(error_description(payload), api_key=api_key)
    prefix = f"上游错误（HTTP {status}）" if status is not None else "上游错误"
    value = f"{prefix}：{detail or fallback or '未返回具体错误描述。'}"
    return (
        value if len(value) <= MAX_DISPLAY_ERROR else value[: MAX_DISPLAY_ERROR - 8] + "…（已截断）"
    )
