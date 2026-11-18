"""无密钥的渠道预设与参考模型提示；仅供配置引导，不自动启用模型。"""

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


_PRESETS = (
    (
        "openai",
        "OpenAI",
        "openai",
        "https://api.openai.com/v1",
        "remote",
        "OpenAI Images；按账号实际开通的模型配置能力。",
        "https://developers.openai.com/api/docs/guides/image-generation",
        (),
    ),
    (
        "gemini",
        "Google Gemini",
        "gemini",
        "https://generativelanguage.googleapis.com/v1beta",
        "remote",
        "Gemini 原生 generateContent；尺寸映射为比例与分辨率档位，实际像素由模型决定。",
        "https://ai.google.dev/api/generate-content",
        (),
    ),
    (
        "qwen",
        "阿里云百炼 · 千问",
        "qwen_image",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "builtin",
        "仅千问图像同步接口；不含万相异步接口。可替换为业务空间专属域名，地域须与 Key 一致。",
        "https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference",
        ("qwen-image-3.0-pro", "qwen-image-3.0", "qwen-image-2.1-pro", "qwen-image-2.1-turbo"),
    ),
    (
        "seedream",
        "火山方舟 · Seedream",
        "seedream",
        "https://ark.cn-beijing.volces.com/api/v3",
        "builtin",
        "支持单图与组图；组图数量是上限。可手动填写控制台中的模型 ID 或推理接入点。",
        "https://console.volcengine.com/ark/region%3Acn-beijing/docs/image-generation-api",
        ("doubao-seedream-5-0-lite-260128",),
    ),
    (
        "siliconflow",
        "硅基流动",
        "siliconflow",
        "https://api.siliconflow.cn/v1",
        "remote",
        "专用 image_size / images 协议；单次一张，不会自动发起多次付费请求。",
        "https://api-docs.siliconflow.cn/docs/api/images-generations-post",
        (),
    ),
    (
        "custom",
        "自定义 OpenAI 兼容",
        "openai",
        "",
        "remote",
        "适用于提供 Images API 的自建网关；仅支持 Chat 或 Responses 的服务不能直接使用。",
        "https://developers.openai.com/api/docs/guides/image-generation",
        (),
    ),
)


def list_presets() -> list[dict]:
    """输出公开的渠道配置提示和协议上限，不附带密钥或自动开通模型。"""
    return [
        {
            "id": key,
            "name": name,
            "protocol": protocol,
            "protocol_label": dict(PROTOCOL_CHOICES)[protocol],
            "base_url": url,
            "reference_field": "image",
            "description": description,
            "docs_url": docs,
            "discovery_mode": mode,
            "discovery_notice": "内置参考列表，尚未验证密钥与模型权限；请在厂商控制台核对。"
            if mode == "builtin"
            else "拉取上游模型目录；目录不代表每个模型均可生图。",
            "model_hints": list(hints),
            "capabilities": asdict(CAPABILITIES[protocol]),
        }
        for key, name, protocol, url, mode, description, docs, hints in _PRESETS
    ]


def hints_for_protocol(protocol: str) -> list[str]:
    """读取协议的内置参考模型名称；列表只作配置提示，不代表已验证可用。"""
    return next((list(row[-1]) for row in _PRESETS if row[2] == protocol), [])
