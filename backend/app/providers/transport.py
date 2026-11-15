"""Bounded HTTP responses and untrusted image downloads; never retry billable requests."""
import base64
import ipaddress
import json
import socket
from io import BytesIO
from time import monotonic
import httpx
from PIL import Image
from .types import GeneratedImage, ProviderError, ProviderUncertain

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
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Invalid image size")
    with Image.open(BytesIO(data), formats=tuple(IMAGE_FORMATS)) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS or getattr(source, "is_animated", False):
            raise ValueError("Unsupported image dimensions or animation")
        content_type, extension = IMAGE_FORMATS[source.format]
        source.load()
    return GeneratedImage(data, content_type, extension)



def _public_address(url: httpx.URL) -> str:
    port = url.port or (443 if url.scheme == "https" else 80)
    addresses = [
        ipaddress.ip_address(info[4][0])
        for info in socket.getaddrinfo(url.raw_host.decode("ascii"), port, type=socket.SOCK_STREAM)
    ]
    if not addresses or any(
        not address.is_global or address.is_multicast or address.is_reserved for address in addresses
    ):
        raise ValueError("Image URL does not resolve to a public address")
    # Prefer IPv4 when the container has no IPv6 route.
    return str(min(addresses, key=lambda address: address.version))



def _download_image(url: httpx.URL, deadline: float) -> bytes:
    # The connection uses the checked address, while HTTP Host and TLS retain
    # the original hostname. Resolving it again could allow a DNS rebind.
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
        except (OSError, ValueError, SyntaxError, httpx.HTTPError, httpx.InvalidURL, Image.DecompressionBombError):
            continue

    if not images:
        raise ProviderUncertain("上游未返回可读取的图片，无法确认生成结果。")
    return images



def _gateway_has_no_image_credentials(response: httpx.Response, deadline: float) -> bool:
    if response.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        return False
    try:
        payload = json.loads(read_bounded(response, MAX_ERROR_JSON_BYTES, deadline))
    except (ValueError, RecursionError):
        return False
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return False
    message = error.get("message")
    # CLIProxyAPI emits this routing error before sending the request upstream.
    return (
        error.get("code") == "internal_server_error"
        and isinstance(message, str)
        and message.startswith("auth_not_found: no auth available (providers=")
    )



def request_json(base_url: str, endpoint: str, api_key: str, count: int, *, headers: dict | None = None, **body):
    try:
        url = _http_url(base_url)
        if url.query or url.fragment or not api_key or not api_key.isascii() or not api_key.isprintable():
            raise ValueError("Invalid channel configuration")
    except (ValueError, httpx.InvalidURL):
        raise ProviderError("生图渠道的地址或密钥格式无效。") from None
    request_headers = {
        "Authorization": f"Bearer {api_key}", "Accept": "application/json", "Accept-Encoding": "identity",
        **(headers or {}),
    }
    if "x-goog-api-key" in request_headers:
        request_headers.pop("Authorization", None)
    deadline = monotonic() + 180
    try:
        with httpx.Client(timeout=REQUEST_TIMEOUT, trust_env=False, follow_redirects=False) as client:
            with client.stream("POST", str(url).rstrip("/") + endpoint, headers=request_headers, **body) as response:
                status = response.status_code
                if status == 503 and _gateway_has_no_image_credentials(response, deadline):
                    raise ProviderError("生图网关没有可用的上游账号，请联系管理员检查渠道。")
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
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise ProviderError("无法连接生图渠道，请稍后重试。") from None
    except (httpx.HTTPError, ValueError, RecursionError):
        raise ProviderUncertain("读取上游响应时中断，无法确认生成结果。") from None
    return payload, deadline
