"""Validated, persistent example images for prompt templates."""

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

from .auth import require_user
from .db import get_db
from .files import read_reference, write_private_file
from .models import PromptTemplate, User

router = APIRouter(prefix="/api/templates")
logger = logging.getLogger(__name__)
IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.webp")


def example_path(media_root: Path, filename: str) -> Path | None:
    if not IMAGE_NAME.fullmatch(filename):
        return None
    return media_root / "templates" / filename


def remove_example(media_root: Path, filename: str) -> None:
    path = example_path(media_root, filename)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Cannot remove replaced template example %s", filename)


def store_example(upload: UploadFile, media_root: Path) -> str:
    try:
        source = read_reference(upload)
        with Image.open(io.BytesIO(source.data)) as image:
            normalized = ImageOps.exif_transpose(image).convert("RGBA")
            output = io.BytesIO()
            normalized.save(output, format="WEBP", quality=90, method=4)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, "请上传不超过 10 MB、2000 万像素的静态 JPEG、PNG 或 WebP 图片。") from exc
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
    template = db.get(PromptTemplate, template_id)
    if template is None or (not template.enabled and not user.is_superuser):
        raise HTTPException(404, "模板示例图不存在。")
    path = example_path(request.app.state.settings.media_root, template.example_image)
    if path is None or not path.is_file():
        raise HTTPException(404, "模板示例图不存在。")
    return FileResponse(path, media_type="image/webp")
