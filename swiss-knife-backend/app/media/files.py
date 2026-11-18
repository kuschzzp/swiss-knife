"""私有参考图与任务结果文件的校验、路径生成和原子写入。

上传格式以实际图片解码结果为准，不信任文件名或客户端 MIME。任务文件只
写入由 UUID 组成的站内路径，先写临时文件再替换，避免读到不完整内容。"""

import hashlib
import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError

IMAGE_TYPES = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}
TYPES_BY_EXTENSION = {extension: mime for extension, mime in IMAGE_TYPES.values()}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_PIXELS = 20_000_000
MAX_REFERENCES = 8
MAX_REFERENCE_BYTES = 40 * 1024 * 1024


@dataclass(frozen=True)
class UploadedReference:
    """经过完整解码验证的不可变参考图；摘要用于幂等比较，扩展名来自真实格式。"""

    data: bytes
    extension: str
    digest: str


def read_reference(upload) -> UploadedReference:
    """限制字节数和像素数、拒绝动图并完整解码参考图，再返回实际格式与内容摘要。"""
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
    """按不可伪造的任务 UUID 定位媒体目录，防止将请求文本用作磁盘路径。"""
    return media_root / "jobs" / str(job_id)


def reference_metadata(job) -> list[dict]:
    """统一读取新有序元数据与旧单图快照；旧记录不需要重写图片或摘要。"""
    return list(job.reference_images or []) or (
        [{"extension": job.reference_extension, "digest": job.reference_digest}]
        if job.reference_extension
        else []
    )


def reference_path(media_root: Path, job, position: int = 0) -> Path:
    """根据任务记录中已验证的扩展名生成临时参考图路径。"""
    metadata = reference_metadata(job)
    extension = metadata[position]["extension"] if metadata else job.reference_extension
    filename = "reference" if position == 0 else f"reference-{position}"
    return job_directory(media_root, job.id) / f"{filename}.{extension}"


def reference_paths(media_root: Path, job) -> list[Path]:
    """按提交顺序枚举全部私有参考图，供执行与统一清理使用。"""
    return [reference_path(media_root, job, i) for i in range(len(reference_metadata(job)))]


def asset_path(media_root: Path, asset) -> Path:
    """按所属任务与结果 UUID 生成私有图片路径，避免不同任务覆盖同名文件。"""
    return job_directory(media_root, asset.job_id) / f"{asset.id}.{asset.extension}"


def write_private_file(path: Path, data: bytes) -> None:
    """以私有权限写临时文件，再同目录原子替换；失败时清理临时文件。"""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    try:
        with open(temporary, "xb", opener=_private_opener) as handle:
            handle.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _private_opener(path, flags):
    """限制新建文件为当前服务账号可读写，即使系统默认 umask 较宽也不公开媒体。"""
    return os.open(path, flags, 0o600)
