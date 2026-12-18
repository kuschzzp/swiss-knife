"""参考图按需获取：地址只取自已发布目录，下载经过公网和实际图片校验。"""

from time import monotonic

import httpx
from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from app.library.catalog import get_item
from app.library.references import reference_metadata
from app.library.templates import TEMPLATE_PREFIX
from app.media.files import read_reference
from app.media.template_files import image_metadata, media_type, template_media_path
from app.persistence.models import PromptTemplate
from app.providers.transport import _download_image, _http_url, _validate_image
from app.providers.types import GeneratedImage


def reference_image(db: Session, item_id: str, index: int, media_root=None) -> GeneratedImage:
    """仅用户明确添加时获取指定参考图；不接受客户端任意 URL，不下载整套图库。"""
    item = get_item(db, item_id)
    _, references = reference_metadata(item)
    if index < 0 or index >= len(references):
        raise HTTPException(404, "这张参考图不存在。")
    url = references[index].get("url")
    if item.id.startswith(TEMPLATE_PREFIX):
        template = db.get(PromptTemplate, int(item.id.removeprefix(TEMPLATE_PREFIX)))
        if template is None or not template.enabled:
            raise HTTPException(404, "模板不存在或已停用。")
        # 目录展示会过滤重复项并允许更换封面，按实际 URL 匹配，避免索引错位。
        source = next(
            (
                image
                for image, metadata in zip(
                    template.reference_images or [],
                    image_metadata(template.id, template.reference_images or []),
                )
                if metadata["url"] == url
            ),
            None,
        )
        if source is None or media_root is None:
            raise HTTPException(404, "模板参考图暂时不可用。")
        path = template_media_path(media_root, source["filename"])
        if path is None or not path.is_file():
            raise HTTPException(404, "模板参考图暂时不可用。")
        try:
            with path.open("rb") as stream:
                reference = read_reference(UploadFile(file=stream, size=path.stat().st_size))
            return GeneratedImage(
                reference.data, media_type(source["filename"]), reference.extension
            )
        except (OSError, ValueError):
            raise HTTPException(404, "模板参考图暂时不可用。") from None
    # SQLite 使用 BEGIN IMMEDIATE；下载前结束读取事务，避免网络等待阻塞生图任务。
    db.rollback()
    try:
        image = _validate_image(_download_image(_http_url(url), monotonic() + 30))
        if len(image.data) > 10 * 1024 * 1024:
            raise ValueError("Reference image exceeds upload limit")
        return image
    except (
        OSError,
        ValueError,
        TypeError,
        TimeoutError,
        SyntaxError,
        httpx.HTTPError,
        httpx.InvalidURL,
        Image.DecompressionBombError,
    ):
        raise HTTPException(502, "参考图暂时无法获取，请稍后重试或自行上传。") from None
