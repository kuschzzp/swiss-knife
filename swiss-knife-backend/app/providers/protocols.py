"""双协议配置目录与模型尺寸建议；只提供编辑默认值，不声明模型权限。"""

import re
from dataclasses import asdict

from app.providers import CAPABILITIES, PROTOCOL_CHOICES

GPT_IMAGE_SIZES = (
    "auto",
    "1024x1024",
    "1024x1536",
    "1536x1024",
    "960x1280",
    "1280x960",
    "1024x1280",
    "1280x1024",
    "864x1536",
    "1536x864",
    "1792x768",
)


def suggested_model_sizes(protocol: str, model: str) -> list[str]:
    """仅为已知GPT Image 2系列提供配置草稿，不改写已保存模型的显式能力。"""
    known = protocol == "openai" and re.fullmatch(
        r"gpt-image-2(?:\.[56])?(?:-(?:sunburst|flare))?(?:-\d{4}-\d{2}-\d{2})?", model
    )
    return list(GPT_IMAGE_SIZES) if known else ["1024x1024"]


def list_protocols() -> list[dict]:
    """提供两个请求协议的默认地址和硬上限，不绑定服务商或账号权限。"""
    urls = {
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
    }
    return [
        {
            "protocol": protocol,
            "label": label,
            "base_url": urls[protocol],
            "capabilities": asdict(CAPABILITIES[protocol]),
        }
        for protocol, label in PROTOCOL_CHOICES
    ]
