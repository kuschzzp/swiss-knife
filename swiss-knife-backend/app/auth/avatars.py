"""私人头像的校验、重编码和受控路径；不复用任务图片的七日保留目录。"""

import io
import logging
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps

from app.media.files import read_reference, write_private_file

MAX_AVATAR_BYTES = 5 * 1024 * 1024
AVATAR_NAME = re.compile(r"[0-9a-f]{32}\.webp")
logger = logging.getLogger(__name__)


def avatar_path(root: Path, user_id: int, filename: str) -> Path | None:
    """账号目录和服务端随机文件名双重隔离，拒绝任意路径输入。"""
    if not AVATAR_NAME.fullmatch(filename):
        return None
    return root / "avatars" / str(user_id) / filename


def remove_avatar(root: Path, user_id: int, filename: str) -> None:
    """替换完成后尽力清理旧图，清理失败不撤销已经成功提交的头像。"""
    path = avatar_path(root, user_id, filename)
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Cannot remove replaced avatar for user %s", user_id)


def store_avatar(upload: UploadFile, root: Path, user_id: int) -> str:
    """限制五兆、静态格式和像素；裁切为512方图并去除原始元数据。"""
    try:
        if upload.size is not None and upload.size > MAX_AVATAR_BYTES:
            raise ValueError("头像过大")
        data = upload.file.read(MAX_AVATAR_BYTES + 1)
        if not data or len(data) > MAX_AVATAR_BYTES:
            raise ValueError("头像为空或过大")
        # 共用完整解码及像素/动图校验；本模块额外收紧头像的字节上限。
        verified = read_reference(UploadFile(io.BytesIO(data), size=len(data)))
        with Image.open(io.BytesIO(verified.data)) as image:
            normalized = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (512, 512))
            output = io.BytesIO()
            normalized.save(output, "WEBP", quality=88, method=4)
    except (ValueError, OSError) as exc:
        raise HTTPException(
            400, "请上传不超过 5 MB、2000 万像素的静态 JPEG、PNG 或 WebP 头像。"
        ) from exc
    filename = uuid4().hex + ".webp"
    write_private_file(avatar_path(root, user_id, filename), output.getvalue())
    return filename
