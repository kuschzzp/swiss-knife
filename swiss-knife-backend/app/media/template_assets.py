"""旧提示词模板示例图的私有存储与受控读取。

示例图与定期清理的任务目录分离，替换时由后台服务协调数据库引用和文件补偿。
这里只接受服务端生成的文件名，不允许管理员输入任意媒体路径。"""

import io
import logging
import re
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.auth.sessions import require_user
from app.library.models import CatalogItem
from app.library.templates import TEMPLATE_PREFIX
from app.media.files import read_reference, write_private_file
from app.media.template_files import media_type, template_media_path
from app.persistence.database import get_db
from app.persistence.models import PromptTemplate, User

router = APIRouter(prefix="/api/templates")
logger = logging.getLogger(__name__)
IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.webp")


def visible_template(db: Session, template_id: int, user: User) -> PromptTemplate:
    template = db.get(PromptTemplate, template_id)
    if template is None or (not template.enabled and not user.is_superuser):
        raise HTTPException(404, "模板图片不存在。")
    mirror = db.get(CatalogItem, f"{TEMPLATE_PREFIX}{template_id}")
    if (
        not user.is_superuser
        and mirror is not None
        and (mirror.status != "published" or not mirror.available)
    ):
        raise HTTPException(404, "模板图片不存在。")
    return template


@router.get("/{template_id}/media/{filename}/")
def template_media(
    template_id: int,
    filename: str,
    request: Request,
    user: Annotated[User, Depends(require_user)],
    db: Annotated[Session, Depends(get_db)],
):
    template = visible_template(db, template_id, user)
    filenames = {
        image["filename"]
        for image in [
            *(template.result_images or []),
            *(template.reference_images or []),
        ]
    }
    path = template_media_path(request.app.state.settings.media_root, filename)
    if filename not in filenames or path is None or not path.is_file():
        raise HTTPException(404, "模板图片不存在。")
    return FileResponse(
        path,
        media_type=media_type(filename),
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def example_path(media_root: Path, filename: str) -> Path | None:
    """只接受服务端生成的 WebP 文件名，不允许路径分隔符或相对路径穿越。"""
    if not IMAGE_NAME.fullmatch(filename):
        return None
    return media_root / "templates" / filename


def remove_example(media_root: Path, filename: str) -> None:
    """尽力删除已替换的模板图；删除失败记录日志，不回滚已成功更新的模板。"""
    path = example_path(media_root, filename)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Cannot remove replaced template example %s", filename)


def store_example(upload: UploadFile, media_root: Path) -> str:
    """复用参考图校验，去除方向和元数据差异并写成统一 WebP；返回随机文件名。"""
    try:
        source = read_reference(upload)
        with Image.open(io.BytesIO(source.data)) as image:
            normalized = ImageOps.exif_transpose(image).convert("RGBA")
            output = io.BytesIO()
            normalized.save(output, format="WEBP", quality=90, method=4)
    except (ValueError, OSError) as exc:
        raise HTTPException(
            400, "请上传不超过 10 MB、2000 万像素的静态 JPEG、PNG 或 WebP 图片。"
        ) from exc
    filename = uuid4().hex + ".webp"
    write_private_file(media_root / "templates" / filename, output.getvalue())
    return filename


@router.get("/{template_id}/example/")
def template_example(
    template_id: int,
    request: Request,
    user: Annotated[User, Depends(require_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """登录后读取模板示例；停用模板仅管理员可访问，缺失文件统一返回 404。"""
    template = db.get(PromptTemplate, template_id)
    if template is None or (not template.enabled and not user.is_superuser):
        raise HTTPException(404, "模板示例图不存在。")
    # 隐藏素材后普通用户不能通过旧模板示例直链绕过可见性。
    mirror = db.get(CatalogItem, f"{TEMPLATE_PREFIX}{template_id}")
    if (
        not user.is_superuser
        and mirror is not None
        and (mirror.status != "published" or not mirror.available)
    ):
        raise HTTPException(404, "模板示例图不存在。")
    path = example_path(request.app.state.settings.media_root, template.example_image)
    if path is None or not path.is_file():
        raise HTTPException(404, "模板示例图不存在。")
    return FileResponse(path, media_type="image/webp")
