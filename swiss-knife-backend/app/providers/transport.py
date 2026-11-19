"""不可信图片下载与格式校验；约束响应大小、截止时间、公网DNS及重定向。"""

import base64
import ipaddress
import logging
import socket
from io import BytesIO
from time import monotonic

import anyio
import httpx
from PIL import Image

from app.core.logging import log_event
from app.providers.deadlines import run_before_deadline
from app.providers.types import GeneratedImage, ProviderUncertain

LOGGER = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_ENCODED_IMAGE_BYTES = (MAX_IMAGE_BYTES + 2) // 3 * 4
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


async def read_bounded_async(response: httpx.Response, maximum: int, deadline: float) -> bytes:
    """按实际网络分块读取；总超时由外层取消作用域约束，不能被空白心跳重置。"""
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise ValueError("Unexpected content encoding")
    declared_size = response.headers.get("content-length")
    if declared_size and int(declared_size) > maximum:
        raise ValueError("Response too large")
    content = bytearray()
    async for chunk in response.aiter_raw():
        if monotonic() >= deadline:
            raise TimeoutError("Generation deadline exceeded")
        if len(content) + len(chunk) > maximum:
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


def _make_download_transport() -> httpx.AsyncBaseTransport:
    """独立下载连接池与测试替换点；不允许底层重试或连接复用绕过DNS固定。"""
    return httpx.AsyncHTTPTransport(
        retries=0, limits=httpx.Limits(max_keepalive_connections=0), trust_env=False
    )


def _download_image(url: httpx.URL, deadline: float) -> bytes:
    # 连接使用刚验证的 IP，同时保留原始 Host 与 TLS SNI。
    # 如果下载时再次解析域名，攻击者可能通过 DNS 重绑定切换为内网地址。
    """每次重定向重新检查公网 DNS；连接使用已验证 IP，Host 与 TLS SNI 保留原域名。"""

    async def download():
        target = url
        async with httpx.AsyncClient(
            timeout=DOWNLOAD_TIMEOUT,
            trust_env=False,
            follow_redirects=False,
            limits=httpx.Limits(max_keepalive_connections=0),
            transport=_make_download_transport(),
        ) as client:
            for _ in range(4):
                address = await anyio.to_thread.run_sync(
                    _public_address, target, abandon_on_cancel=True
                )
                async with client.stream(
                    "GET",
                    target.copy_with(host=address),
                    headers={"Host": target.netloc.decode("ascii"), "Accept-Encoding": "identity"},
                    extensions={"sni_hostname": target.raw_host.decode("ascii")},
                ) as response:
                    if response.is_redirect and response.headers.get("location"):
                        target = _http_url(str(target.join(response.headers["location"])))
                        continue
                    response.raise_for_status()
                    return await read_bounded_async(response, MAX_IMAGE_BYTES, deadline)
        raise ValueError("Too many image redirects")

    return run_before_deadline(download, deadline)


def _parse_images(payload: object, count: int, deadline: float) -> list[GeneratedImage]:
    """兼容 Base64 与 URL 结果，逐张校验后仅保留实际有效图片；全无结果时抛出失败。"""
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        log_event(
            LOGGER,
            logging.WARNING,
            "provider.images_invalid",
            "上游图片结果结构无效",
            reason="invalid_result_structure",
            uncertain=True,
        )
        raise ProviderUncertain("生图失败：上游返回的结果格式异常，请点击重新生成。")

    images = []
    for image_index, entry in enumerate(entries[:count]):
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
            log_event(
                LOGGER,
                logging.DEBUG,
                "provider.image_rejected",
                "上游返回的一张图片无法读取",
                exc_info=True,
                image_index=image_index,
                reason="unreadable_image",
            )
            continue

    if not images:
        log_event(
            LOGGER,
            logging.WARNING,
            "provider.images_invalid",
            "上游未返回任何可读取图片",
            reason="no_readable_images",
            uncertain=True,
        )
        raise ProviderUncertain("生图失败：上游未返回可读取的图片，请点击重新生成。")
    return images
