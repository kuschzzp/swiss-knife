"""协议传输能力上限与尺寸映射；此处能力不代表管理员配置的模型实际权限。"""

import re
from dataclasses import dataclass
from math import gcd

from app.providers.types import ProviderError

QUALITY_OPTIONS = ("low", "medium", "high", "xhigh", "max")
BACKGROUND_OPTIONS = ("opaque", "transparent")
OUTPUT_FORMATS = ("png", "webp", "jpeg")
COMPLEXITY_OPTIONS = ("low", "medium", "high")
MODERATION_OPTIONS = ("low", "auto")
INPUT_FIDELITY_OPTIONS = ("high", "low")
STANDARD_OPENAI_SIZES = {"auto", "1024x1024", "1536x1024", "1024x1536"}
MAX_OPENAI_EDGE = 3840
MAX_OPENAI_AREA = 3840 * 2160
EXPERIMENTAL_OPENAI_AREA = 2560 * 1440


@dataclass(frozen=True)
class Capabilities:
    """不可变协议硬上限；普通画图设置不再由后台模型目录元数据收缩。"""

    max_images: int = 1
    reference: bool = True
    quality_options: tuple[str, ...] = ()
    background_options: tuple[str, ...] = ()
    max_references: int = 1
    output_formats: tuple[str, ...] = ("png",)
    output_compression: bool = False
    complexity_options: tuple[str, ...] = ()
    moderation_options: tuple[str, ...] = ()
    input_fidelity: bool = False
    mask: bool = False
    markup: bool = False
    custom_size: bool = False


CAPABILITIES = {
    "openai": Capabilities(
        max_images=10,
        reference=True,
        quality_options=QUALITY_OPTIONS,
        background_options=BACKGROUND_OPTIONS,
        max_references=16,
        output_formats=OUTPUT_FORMATS,
        output_compression=True,
        complexity_options=COMPLEXITY_OPTIONS,
        moderation_options=MODERATION_OPTIONS,
        input_fidelity=True,
        mask=True,
        markup=True,
        custom_size=True,
    ),
    "gemini": Capabilities(max_references=8),
}


def model_capabilities(model) -> dict:
    """读取模型声明的可选能力；旧记录缺列时按保守默认值处理。"""
    return {
        "output_formats": list(getattr(model, "output_formats", None) or ["png"]),
        "output_compression": bool(getattr(model, "supports_output_compression", False)),
        "complexity_options": list(getattr(model, "complexity_options", None) or []),
        "moderation_options": list(getattr(model, "moderation_options", None) or []),
        "input_fidelity": bool(getattr(model, "supports_input_fidelity", False)),
        "mask": bool(getattr(model, "supports_mask", False)),
        "markup": bool(getattr(model, "supports_markup", False)),
        "custom_size": bool(getattr(model, "supports_custom_size", False)),
        "max_references": int(getattr(model, "max_references", 0) or 0),
    }


def model_reference_limit(model) -> int:
    """将管理员模型权限与当前协议参考图硬上限取交集。"""
    limits = CAPABILITIES.get(model.channel.protocol)
    if not model.supports_reference or limits is None or not limits.reference:
        return 0
    configured = int(getattr(model, "max_references", 0) or limits.max_references)
    return max(0, min(configured, limits.max_references))


PROTOCOL_CHOICES = (
    ("openai", "OpenAI"),
    ("gemini", "Gemini"),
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


def supports_arbitrary_size(upstream_model: str) -> bool:
    """只有 GPT Image 2 / 2.5 / 2.6 官方支持任意 16 倍数分辨率。"""
    return re.match(r"^gpt-image-2(?:\.\d+)?(?:$|[-_])", upstream_model or "", re.I) is not None


def requires_standard_size(upstream_model: str) -> bool:
    """GPT Image 1 系列只支持标准尺寸，未知/网关模型仍以管理员白名单为准。"""
    return re.match(r"^gpt-image-(?!2(?:\.\d+)?(?:$|[-_]))", upstream_model or "", re.I) is not None


def validate_openai_size(
    size: str,
    *,
    upstream_model: str = "",
    allow_arbitrary: bool = False,
    configured_sizes: list[str] | tuple[str, ...] = (),
) -> None:
    """按官方文档校验 16 倍数、1:3–3:1、最大 3840x2160；未知模型需显式开启。"""
    if size == "auto":
        return
    match = re.fullmatch(r"([1-9][0-9]{0,4})x([1-9][0-9]{0,4})", size)
    if match is None:
        raise ProviderError("图片尺寸无效，请选择自动比例或有效的正整数像素尺寸。")
    width, height = int(match.group(1)), int(match.group(2))
    if width % 16 or height % 16:
        raise ProviderError("OpenAI 图片宽高都必须是 16 的倍数。")
    if not (width / height >= 1 / 3 and width / height <= 3):
        raise ProviderError("OpenAI 图片宽高比必须在 1:3 到 3:1 之间。")
    if max(width, height) > MAX_OPENAI_EDGE or width * height > MAX_OPENAI_AREA:
        raise ProviderError("OpenAI 图片最长边不能超过 3840，且总像素不能超过 3840x2160。")
    if allow_arbitrary or supports_arbitrary_size(upstream_model):
        return
    if size not in STANDARD_OPENAI_SIZES and (
        requires_standard_size(upstream_model) or size not in set(configured_sizes)
    ):
        raise ProviderError("当前模型只支持自动尺寸或已配置的标准尺寸。")


def validate_input_fidelity(upstream_model: str, value: str | None) -> None:
    """按官方模型代际限制输入保真度；未知/网关模型由管理员能力声明决定。"""
    if value is None:
        return
    name = (upstream_model or "").lower()
    if re.match(r"^gpt-image-2(?:\.\d+)?(?:$|[-_])", name):
        raise ProviderError("该模型不支持输入保真度，请使用默认值。")
    if name.startswith("gpt-image-1-mini") and value != "low":
        raise ProviderError("该模型仅支持低输入保真度。")


def validate_generation_options(
    *,
    size: str,
    count: int,
    quality: str,
    background: str,
    output_format: str = "png",
    output_compression: int | None = None,
    complexity: str | None = None,
    moderation: str = "auto",
    input_fidelity: str | None = None,
) -> None:
    """统一公共输入边界；允许合法自定义像素尺寸，不依赖某条模型目录的已配置选项。"""
    if type(count) is not int or not 1 <= count <= 10:
        raise ProviderError("单次生成张数必须在 1 至 10 张之间。")
    if quality not in {"auto", *QUALITY_OPTIONS} or background not in {
        "auto",
        *BACKGROUND_OPTIONS,
    }:
        raise ProviderError("质量或背景设置无效。")
    if output_format not in OUTPUT_FORMATS:
        raise ProviderError("当前仅支持 png、webp 或 jpeg 输出格式。")
    if output_compression is not None and (
        type(output_compression) is not int or not 0 <= output_compression <= 100
    ):
        raise ProviderError("输出压缩率必须是 0 到 100 之间的整数。")
    if output_compression is not None and output_format not in {"webp", "jpeg"}:
        raise ProviderError("输出压缩率仅适用于 webp 或 jpeg 格式。")
    if complexity is not None and complexity not in COMPLEXITY_OPTIONS:
        raise ProviderError("图片规划复杂度设置无效。")
    if moderation not in MODERATION_OPTIONS:
        raise ProviderError("内容审核级别设置无效。")
    if input_fidelity is not None and input_fidelity not in INPUT_FIDELITY_OPTIONS:
        raise ProviderError("输入保真度设置无效。")
    if background == "transparent" and output_format not in {"png", "webp"}:
        raise ProviderError("透明背景只能输出 png 或 webp 格式。")
    if (
        not isinstance(size, str)
        or re.fullmatch(r"auto|[1-9][0-9]{0,4}x[1-9][0-9]{0,4}", size) is None
    ):
        raise ProviderError("图片尺寸无效，请选择自动比例或有效的正整数像素尺寸。")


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
    output_formats: list[str] | None = None,
    supports_output_compression: bool = False,
    complexity_options: list[str] | None = None,
    moderation_options: list[str] | None = None,
    supports_input_fidelity: bool = False,
    supports_mask: bool = False,
    supports_markup: bool = False,
    supports_custom_size: bool = False,
    max_references: int = 0,
    upstream_model: str = "",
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
    if not set(output_formats or ["png"]) <= set(limits.output_formats):
        raise ProviderError("该协议不支持所选的输出格式。")
    if supports_output_compression and not limits.output_compression:
        raise ProviderError("该协议不支持输出压缩率。")
    if not set(complexity_options or []) <= set(limits.complexity_options):
        raise ProviderError("该协议不支持所选的规划复杂度。")
    if not set(moderation_options or []) <= set(limits.moderation_options):
        raise ProviderError("该协议不支持所选的内容审核级别。")
    if supports_input_fidelity and not limits.input_fidelity:
        raise ProviderError("该协议不支持输入保真度。")
    if supports_mask and not limits.mask:
        raise ProviderError("该协议不支持遮罩图。")
    if supports_markup and not limits.markup:
        raise ProviderError("该协议不支持标记图。")
    if not 0 <= max_references <= limits.max_references:
        raise ProviderError(f"该协议参考图上限为 {limits.max_references} 张。")
    if protocol == "gemini":
        for size in sizes:
            gemini_image_config(size)
    elif protocol == "openai":
        if supports_custom_size and requires_standard_size(upstream_model):
            raise ProviderError("该模型只支持标准尺寸，不能开启任意尺寸。")
        for size in sizes:
            validate_openai_size(
                size,
                upstream_model=upstream_model,
                allow_arbitrary=supports_custom_size,
                configured_sizes=sizes,
            )
