"""Stable application port, with explicit adapters and shared request validation."""
from functools import partial
from typing import Protocol

from .adapters import gemini, json_images, openai
from .capabilities import validate_model_capabilities
from .transport import MAX_IMAGE_BYTES, REFERENCE_TYPES
from .types import GeneratedImage, ProviderError, ReferenceImage



class ImageProvider(Protocol):
    def __call__(self, *, base_url: str, api_key: str, model: str, prompt: str, size: str,
                 count: int, reference: ReferenceImage | None, reference_field: str,
                 quality: str, background: str) -> list[GeneratedImage]: ...


PROVIDERS: dict[str, ImageProvider] = {
    "openai": openai.generate, "gemini": gemini.generate,
    **{name: partial(json_images.generate, name) for name in ("qwen_image", "seedream", "siliconflow")},
}



def generate_images(protocol: str, *, base_url: str, api_key: str, model: str, prompt: str,
                    size: str, count: int = 1, reference: ReferenceImage | None = None,
                    reference_field: str = "image", quality: str = "auto", background: str = "auto") -> list[GeneratedImage]:
    provider = PROVIDERS.get(protocol)
    if provider is None:
        raise ProviderError("当前生图渠道的协议不受支持。")
    if type(count) is not int or not 1 <= count <= 10:
        raise ProviderError("单次生成张数必须在 1 至 10 张之间。")
    if quality not in {"auto", "low", "medium", "high"} or background not in {"auto", "opaque", "transparent"}:
        raise ProviderError("质量或背景设置无效。")
    validate_model_capabilities(protocol, max_images=count, supports_reference=reference is not None,
        quality_options=[] if quality == "auto" else [quality],
        background_options=[] if background == "auto" else [background], sizes=[size])
    if reference and (not reference.data or len(reference.data) > MAX_IMAGE_BYTES
                      or reference.content_type not in REFERENCE_TYPES or reference_field not in {"image", "image[]"}):
        raise ProviderError("参考图或渠道的参考图字段配置无效。")
    if reference and protocol == "qwen_image" and len(reference.data) > 10 * 1024 * 1024:
        raise ProviderError("千问参考图不能超过 10 MB。")
    return provider(base_url=base_url, api_key=api_key, model=model, prompt=prompt, size=size,
        count=count, reference=reference, reference_field=reference_field, quality=quality, background=background)
