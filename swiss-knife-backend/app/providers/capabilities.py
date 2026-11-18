"""协议传输能力上限与尺寸映射；此处能力不代表管理员配置的模型实际权限。"""

from dataclasses import dataclass
from math import gcd

from app.providers.types import ProviderError


@dataclass(frozen=True)
class Capabilities:
    """不可变协议硬上限；模型的实际可用能力还受后台配置约束。"""

    max_images: int = 1
    reference: bool = True
    quality_options: tuple[str, ...] = ()
    background_options: tuple[str, ...] = ()
    max_references: int = 1


CAPABILITIES = {
    "openai": Capabilities(10, True, ("low", "medium", "high"), ("opaque", "transparent"), 8),
    "gemini": Capabilities(max_references=8),
    "qwen_image": Capabilities(6),
    "seedream": Capabilities(10, max_references=8),
    "siliconflow": Capabilities(),
}


def model_reference_limit(model) -> int:
    """将管理员模型权限与当前协议参考图硬上限取交集。"""
    limits = CAPABILITIES.get(model.channel.protocol)
    return limits.max_references if model.supports_reference and limits and limits.reference else 0


PROTOCOL_CHOICES = (
    ("openai", "OpenAI Images 兼容"),
    ("gemini", "Google Gemini 原生"),
    ("qwen_image", "阿里云千问图像（同步）"),
    ("seedream", "火山方舟 Seedream"),
    ("siliconflow", "硅基流动 Images"),
)
GEMINI_RATIOS = {
    "1:1",
    "1:4",
    "4:1",
    "1:8",
    "8:1",
    "2:3",
    "3:2",
    "3:4",
    "4:3",
    "4:5",
    "5:4",
    "9:16",
    "16:9",
    "21:9",
}


def gemini_image_config(size: str) -> dict:
    """将像素表达转换为 Gemini 支持的最简比例与分辨率档位；返回值不保证精确输出像素。"""
    if size == "auto":
        return {}
    try:
        width, height = map(int, size.split("x"))
        divisor = gcd(width, height)
        ratio = f"{width // divisor}:{height // divisor}"
        if width < 1 or height < 1 or ratio not in GEMINI_RATIOS or max(width, height) > 4096:
            raise ValueError()
    except (ValueError, ZeroDivisionError):
        raise ProviderError("Gemini 尺寸需要有效的受支持比例，最长边不超过 4096。") from None
    # Gemini 接收比例和分辨率档位，而不是用户填写的精确像素尺寸。
    return {
        "aspectRatio": ratio,
        "imageSize": "1K"
        if max(width, height) <= 1024
        else "2K"
        if max(width, height) <= 2048
        else "4K",
    }


def validate_model_capabilities(
    protocol: str,
    *,
    max_images: int,
    supports_reference: bool,
    quality_options: list,
    background_options: list,
    sizes: list[str],
) -> None:
    """校验管理员配置与执行参数未越过协议能力；不通过时不得发送付费请求。"""
    limits = CAPABILITIES.get(protocol)
    if limits is None:
        raise ProviderError("当前生图渠道的协议不受支持。")
    if not 1 <= max_images <= limits.max_images:
        raise ProviderError(
            f"该协议单次最多支持 {limits.max_images} 张，不会自动拆成多次付费请求。"
        )
    if supports_reference and not limits.reference:
        raise ProviderError("该协议不支持参考图。")
    if not set(quality_options) <= set(limits.quality_options) or not set(
        background_options
    ) <= set(limits.background_options):
        raise ProviderError("该协议不支持所选的质量或背景参数。")
    if protocol == "gemini":
        for size in sizes:
            gemini_image_config(size)
