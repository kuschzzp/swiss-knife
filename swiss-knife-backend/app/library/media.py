"""参考图按需获取：地址只取自已发布目录，下载经过公网和实际图片校验。"""

from time import monotonic

import httpx
from fastapi import HTTPException
from PIL import Image
from sqlalchemy.orm import Session

from app.library.catalog import get_item
from app.library.references import reference_metadata
from app.providers.transport import _download_image, _http_url, _validate_image
from app.providers.types import GeneratedImage


def reference_image(db: Session, item_id: str, index: int) -> GeneratedImage:
    """仅用户明确添加时获取指定参考图；不接受客户端任意 URL，不下载整套图库。"""
    item = get_item(db, item_id)
    _, references = reference_metadata(item)
    if index < 0 or index >= len(references):
        raise HTTPException(404, "这张参考图不存在。")
    url = references[index].get("url")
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
