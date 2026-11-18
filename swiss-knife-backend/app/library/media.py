"""固定版本案例媒体索引；只描述公开素材，不参与私人文件权限或下载。"""

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _media_index() -> dict:
    """素材随发布镜像固定，进程内只解析一次，避免每张卡片重复读大型JSON。"""
    path = Path(__file__).with_name("material-details.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def material_media(item_id: str) -> dict:
    """不存在媒体的自定义目录明确返回空集合，不能用装饰插画冒充生成结果。"""
    return _media_index().get(item_id, {"images": [], "reference_images": []})
