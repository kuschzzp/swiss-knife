"""区分输入参考和生成示例；封面不能成为参考图的兜底来源。"""

import re

from app.library.models import CatalogItem

REFERENCE_REVISION = "refs2:"
_REFERENCE_INTENT = re.compile(
    r"参考图|上传.{0,8}(?:图片|照片|图像)|(?:提供|输入|原始|这张|所附).{0,6}(?:图片|照片|图像)|"
    r"原图|图\s*[1-8一二三四五六七八]|保留.{0,8}(?:人脸|面部|身份|相貌)|"
    r"(?:uploaded|provided|attached|reference|input|original|this|same)\s+"
    r"(?:image|photo|picture|face|person)|image\s*[1-8]",
    re.IGNORECASE,
)


def prompt_uses_reference(prompt: str) -> bool:
    """仅识别文本中明确的输入图意图，不能从存在示例图片推断必须图生图。"""
    return bool(_REFERENCE_INTENT.search(prompt))


def reference_metadata(item: CatalogItem) -> tuple[bool, list[dict]]:
    """同时修复旧订阅的误判；新版本保留显式 edit 模式，原参考图仍排除结果图。"""
    suggested = item.requires_reference
    if item.subscription_id and not item.source_revision.startswith(REFERENCE_REVISION):
        suggested = prompt_uses_reference(item.prompt)
    if not suggested:
        return False, []
    result_urls = {item.cover_url} | {
        image.get("url") for image in (item.images or []) if image.get("role") == "result"
    }
    references = []
    seen = set()
    for image in item.reference_images or []:
        url = image.get("url")
        if (
            not url
            or url in result_urls
            or url in seen
            or image.get("role") not in (None, "reference")
        ):
            continue
        references.append({**image, "role": "reference"})
        seen.add(url)
    return True, references[:16]
