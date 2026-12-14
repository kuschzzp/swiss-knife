"""本地图片工具入口与受限处理：抠图、等比放大和画质增强。

这些操作不调用生图渠道、不占用生图额度，也不写入七天生成任务。单独限制
输入输出像素；CPU 抠图用进程内信号量限制并发，防止多个大图耗尽内存。"""

import io
import logging
import os
from functools import lru_cache
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from app.auth.sessions import require_csrf, require_user
from app.core.paths import MODELS_DIRECTORY

router = APIRouter(prefix="/api/tools")
logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MAX_INPUT_PIXELS = 12_000_000
MAX_OUTPUT_PIXELS = 20_000_000
background_slot = BoundedSemaphore(1)

# 在 rembg 延迟导入前固定缓存根目录，避免模型散落到当前用户的 home 目录。
os.environ["U2NET_HOME"] = str(MODELS_DIRECTORY)


@lru_cache(maxsize=1)
def background_session():
    """延迟创建并复用唯一 CPU 抠图会话，避免每次请求重复加载模型。"""
    from rembg import new_session

    return new_session("u2netp", providers=["CPUExecutionProvider"])


def remove_background(source):
    """通过延迟导入调用本地抠图模型，保持其他工具不依赖模型已加载。"""
    from rembg import remove

    return remove(source, session=background_session())


def open_upload(upload):
    """限制真实图片格式、静态帧与像素数，按 EXIF 修正方向后转换为 RGBA。"""
    with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > MAX_INPUT_PIXELS or getattr(image, "is_animated", False):
            raise ValueError
        return ImageOps.exif_transpose(image).convert("RGBA")


def enhance(source):
    """在 RGB 上增强对比度、色彩和锐度，同时保留原始透明通道。"""
    alpha = source.getchannel("A")
    image = ImageEnhance.Contrast(source.convert("RGB")).enhance(1.12)
    image = ImageEnhance.Color(image).enhance(1.08)
    image = image.filter(ImageFilter.UnsharpMask(radius=1.4, percent=100, threshold=3))
    image.putalpha(alpha)
    return image


@router.post("/{operation}/", dependencies=[Depends(require_user), Depends(require_csrf)])
def process_image(
    operation: str,
    image: Annotated[UploadFile | None, File()] = None,
    scale: Annotated[str, Form()] = "2",
):
    """验证工具与输入限制后执行本地处理，抠图槽位在任何失败分支都必须释放。"""
    if operation not in {"remove-background", "upscale", "enhance"}:
        raise HTTPException(404, "找不到这个图片工具。")
    if image is None or (image.size is not None and image.size > MAX_UPLOAD_BYTES):
        raise HTTPException(400, "请选择不超过 12 MB 的 JPG、PNG 或 WebP 图片。")

    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "请选择不超过 12 MB 的 JPG、PNG 或 WebP 图片。")
    try:
        source = open_upload(io.BytesIO(data))
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
        SyntaxError,
    ) as exc:
        raise HTTPException(400, "无法读取这张图片。请使用不超过 1200 万像素的静态图片。") from exc

    if operation == "upscale":
        if scale not in {"2", "4"}:
            raise HTTPException(400, "请选择 2 倍或 4 倍放大。")
        factor = int(scale)
        width, height = source.width * factor, source.height * factor
        if width * height > MAX_OUTPUT_PIXELS:
            raise HTTPException(400, "放大后超过 2000 万像素。请降低倍数或选择较小的图片。")
        result = source.resize((width, height), Image.Resampling.LANCZOS)
    elif operation == "enhance":
        result = enhance(source)
    else:
        if not background_slot.acquire(blocking=False):
            raise HTTPException(429, "抠图正在处理，请稍后再试。")
        try:
            result = remove_background(source)
        except Exception as exc:
            logger.exception("Local background removal failed")
            raise HTTPException(503, "抠图暂时不可用，请稍后再试。") from exc
        finally:
            background_slot.release()

    output = io.BytesIO()
    result.save(output, "PNG")
    return Response(output.getvalue(), media_type="image/png")
