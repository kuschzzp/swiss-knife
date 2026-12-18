"""模板长期媒体路径及目录表示；文件名由服务器生成，不接受任意磁盘路径。"""

import logging
import re
from pathlib import Path

from app.media.files import TYPES_BY_EXTENSION

logger = logging.getLogger(__name__)
MEDIA_NAME = re.compile(r"[0-9a-f]{32}\.(?:png|jpg|webp)")


def template_media_path(root: Path, filename: str) -> Path | None:
    return root / "templates" / filename if MEDIA_NAME.fullmatch(filename) else None


def image_metadata(template_id: int, images: list[dict]) -> list[dict]:
    return [
        {
            "url": f"/api/templates/{template_id}/media/{image['filename']}/",
            "thumbnail_url": f"/api/templates/{template_id}/media/{image['filename']}/",
            "width": image.get("width", 0),
            "height": image.get("height", 0),
            "role": image["role"],
        }
        for image in images
    ]


def cover_url(template) -> str:
    if template.example_image:
        return f"/api/templates/{template.id}/example/"
    images = image_metadata(template.id, template.result_images or [])
    return images[0]["url"] if images else ""


def remove_media(root: Path, images: list[dict]) -> None:
    for image in images:
        path = template_media_path(root, image["filename"])
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.exception("Cannot remove template media %s", image["filename"])


def media_type(filename: str) -> str:
    return TYPES_BY_EXTENSION[filename.rsplit(".", 1)[-1]]
