"""受限 HTTP 传输与不可信图片下载；有界读取、DNS 固定和计费不确定性在此统一处理。"""

import base64
import ipaddress
import json
import socket
from io import BytesIO
from time import monotonic

import httpx
from PIL import Image

from app.providers.types import GeneratedImage, ProviderError, ProviderUncertain

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_ERROR_JSON_BYTES = 4096
MAX_IMAGE_PIXELS = 20_000_000
MAX_ENCODED_IMAGE_BYTES = (MAX_IMAGE_BYTES + 2) // 3 * 4
REQUEST_TIMEOUT = httpx.Timeout(connect=10, read=120, write=30, pool=5)
DOWNLOAD_TIMEOUT = httpx.Timeout(connect=8, read=15, write=10, pool=5)
IMAGE_FORMATS = {
    "PNG": ("image/png", "png"),
    "JPEG": ("image/jpeg", "jpg"),
    "WEBP": ("image/webp", "webp"),
}
REFERENCE_TYPES = {content_type for content_type, _ in IMAGE_FORMATS.values()}


def _http_url(value: str) -> httpx.URL:
    """解析 HTTP(S) 地址并拒绝用户信息、非法主机和端口，供配置与图片链接复用。"""
    url = httpx.URL(value)
    if (
        url.scheme not in {"http", "https"}
        or not url.host
        or url.userinfo
        or "%" in url.host
        or (url.port is not None and not 1 <= url.port <= 65535)
    ):
        raise ValueError("Invalid HTTP URL")
    return url


def read_bounded(response: httpx.Response, maximum: int, deadline: float) -> bytes:
    """流式读取响应，同时约束累计字节和统一截止时间；拒绝压缩编码防止解压后越界。"""
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise ValueError("Unexpected content encoding")
    declared_size = response.headers.get("content-length")
    if declared_size and int(declared_size) > maximum:
        raise ValueError("Response too large")

    content = bytearray()
    for chunk in response.iter_raw(chunk_size=64 * 1024):
        if monotonic() > deadline or len(content) + len(chunk) > maximum:
            raise ValueError("Response limit exceeded")
        content.extend(chunk)
    return bytes(content)


def _validate_image(data: bytes) -> GeneratedImage:
    """解码实际图片数据确认格式、像素数和静态图约束，不信任上游 MIME 声明。"""
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Invalid image size")
    with Image.open(BytesIO(data), formats=tuple(IMAGE_FORMATS)) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS or getattr(source, "is_animated", False):
            raise ValueError("Unsupported image dimensions or animation")
        content_type, extension = IMAGE_FORMATS[source.format]
        source.load()
    return GeneratedImage(data, content_type, extension)


def _public_address(url: httpx.URL) -> str:
    """解析全部 DNS 地址，任一地址非公网即拒绝；返回已检查地址供后续固定连接。"""
    port = url.port or (443 if url.scheme == "https" else 80)
    addresses = [
        ipaddress.ip_address(info[4][0])
        for info in socket.getaddrinfo(url.raw_host.decode("ascii"), port, type=socket.SOCK_STREAM)
    ]
    if not addresses or any(
        not address.is_global or address.is_multicast or address.is_reserved
        for address in addresses
    ):
        raise ValueError("Image URL does not resolve to a public address")
    # 在容器没有 IPv6 路由时优先采用已验证的 IPv4 地址。
    return str(min(addresses, key=lambda address: address.version))


def _download_image(url: httpx.URL, deadline: float) -> bytes:
    # 连接使用刚验证的 IP，同时保留原始 Host 与 TLS SNI。
    # 如果下载时再次解析域名，攻击者可能通过 DNS 重绑定切换为内网地址。
    """每次重定向重新检查公网 DNS；连接使用已验证 IP，Host 与 TLS SNI 保留原域名。"""
    with httpx.Client(
        timeout=DOWNLOAD_TIMEOUT,
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_keepalive_connections=0),
    ) as client:
        for _ in range(4):
            if monotonic() > deadline:
                raise ValueError("Image download expired")
            address = _public_address(url)
            with client.stream(
                "GET",
                url.copy_with(host=address),
                headers={"Host": url.netloc.decode("ascii"), "Accept-Encoding": "identity"},
                extensions={"sni_hostname": url.raw_host.decode("ascii")},
            ) as response:
                if response.is_redirect and response.headers.get("location"):
                    url = _http_url(str(url.join(response.headers["location"])))
                    continue
                response.raise_for_status()
                return read_bounded(response, MAX_IMAGE_BYTES, deadline)
    raise ValueError("Too many image redirects")


def _parse_images(payload: object, count: int, deadline: float) -> list[GeneratedImage]:
    """兼容 Base64 与 URL 结果，逐张校验后仅保留实际有效图片；全无结果时归为计费不确定。"""
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        raise ProviderUncertain("上游返回的结果格式异常，无法确认生成结果。")

    images = []
    for entry in entries[:count]:
        if not isinstance(entry, dict):
            continue
        encoded = entry.get("b64_json")
        url = entry.get("url")
        try:
            if isinstance(encoded, str) and 0 < len(encoded) <= MAX_ENCODED_IMAGE_BYTES:
                data = base64.b64decode(encoded, validate=True)
            elif isinstance(url, str) and 0 < len(url) <= 8192:
                data = _download_image(_http_url(url), deadline)
            else:
                continue
            images.append(_validate_image(data))
        except (
            OSError,
            ValueError,
            SyntaxError,
            httpx.HTTPError,
            httpx.InvalidURL,
            Image.DecompressionBombError,
        ):
            continue

    if not images:
        raise ProviderUncertain("上游未返回可读取的图片，无法确认生成结果。")
    return images


def _gateway_has_no_image_credentials(response: httpx.Response, deadline: float) -> bool:
    """识别网关在发送到上游之前明确报出的无可用认证错误；不将其他 5xx 误认为确定失败。"""
    if (
        response.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/json"
    ):
        return False
    try:
        payload = json.loads(read_bounded(response, MAX_ERROR_JSON_BYTES, deadline))
    except (ValueError, RecursionError):
        return False
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return False
    message = error.get("message")
    # CLIProxyAPI 在请求尚未发往上游前产生此路由错误，因此可确定未生成。
    return (
        error.get("code") == "internal_server_error"
        and isinstance(message, str)
        and message.startswith("auth_not_found: no auth available (providers=")
    )


def request_json(
    base_url: str, endpoint: str, api_key: str, count: int, *, headers: dict | None = None, **body
):
    """发送一次有截止时间的生图请求；连接前失败与可能已被上游计费的中断分开分类，不自动重试。"""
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
    except (ValueError, httpx.InvalidURL):
        raise ProviderError("生图渠道的地址或密钥格式无效。") from None
    request_headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Accept-Encoding": "identity",
        **(headers or {}),
    }
    if "x-goog-api-key" in request_headers:
        request_headers.pop("Authorization", None)
    deadline = monotonic() + 180
    try:
        with httpx.Client(
            timeout=REQUEST_TIMEOUT, trust_env=False, follow_redirects=False
        ) as client:
            with client.stream(
                "POST", str(url).rstrip("/") + endpoint, headers=request_headers, **body
            ) as response:
                status = response.status_code
                if status == 503 and _gateway_has_no_image_credentials(response, deadline):
                    raise ProviderError("生图网关没有可用的上游账号，请联系管理员检查渠道。")
                # 超时或服务端异常可能发生在生成之后；不得按确定失败自动重试。
                if status in {408, 499} or status >= 500:
                    raise ProviderUncertain(f"上游返回 HTTP {status}，无法确认生成结果。")
                if status in {401, 403}:
                    raise ProviderError("生图渠道鉴权失败，请联系管理员。")
                if status == 429:
                    raise ProviderError("生图渠道暂时限流，请稍后重试。")
                if not response.is_success:
                    raise ProviderError(f"上游拒绝了生图请求（HTTP {status}），请检查模型与参数。")
                maximum = min(MAX_JSON_BYTES, MAX_ENCODED_IMAGE_BYTES * count + 64 * 1024)
                payload = json.loads(read_bounded(response, maximum, deadline))
    # 连接阶段尚未发起请求，可归为确定连接失败；读取中断则保留不确定语义。
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise ProviderError("无法连接生图渠道，请稍后重试。") from None
    except (httpx.HTTPError, ValueError, RecursionError):
        raise ProviderUncertain("读取上游响应时中断，无法确认生成结果。") from None
    return payload, deadline
