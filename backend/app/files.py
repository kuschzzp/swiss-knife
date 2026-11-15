import hashlib
import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError

IMAGE_TYPES = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}
TYPES_BY_EXTENSION = {extension: mime for extension, mime in IMAGE_TYPES.values()}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_PIXELS = 20_000_000


@dataclass(frozen=True)
class UploadedReference:
    data: bytes
    extension: str
    digest: str


def read_reference(upload) -> UploadedReference:
    if upload.size is not None and upload.size > MAX_UPLOAD_BYTES:
        raise ValueError("参考图不能超过 10 MB。")
    data = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("参考图为空或超过 10 MB。")

    try:
        with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
            if image.width * image.height > MAX_UPLOAD_PIXELS:
                raise ValueError("参考图的像素总数不能超过 2000 万。")
            if getattr(image, "is_animated", False):
                raise ValueError("请选择静态参考图。")
            extension, _ = IMAGE_TYPES[image.format]
            image.verify()
        with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
            image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("请选择有效的 JPEG、PNG 或 WebP 图片。") from exc
    return UploadedReference(data, extension, hashlib.sha256(data).hexdigest())


def job_directory(media_root: Path, job_id: UUID) -> Path:
    return media_root / "jobs" / str(job_id)


def reference_path(media_root: Path, job) -> Path:
    return job_directory(media_root, job.id) / f"reference.{job.reference_extension}"


def asset_path(media_root: Path, asset) -> Path:
    return job_directory(media_root, asset.job_id) / f"{asset.id}.{asset.extension}"


def write_private_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    try:
        with open(temporary, "xb", opener=_private_opener) as handle:
            handle.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _private_opener(path, flags):
    return os.open(path, flags, 0o600)
