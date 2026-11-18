"""生图应用端口和适配器注册表；发送付费请求前统一校验协议硬上限。"""

from functools import partial
from typing import Protocol

from app.media.files import MAX_REFERENCE_BYTES, MAX_REFERENCES
from app.providers.adapters import gemini, json_images, openai
from app.providers.capabilities import CAPABILITIES, validate_model_capabilities
from app.providers.transport import MAX_IMAGE_BYTES, REFERENCE_TYPES
from app.providers.types import GeneratedImage, ProviderError, ReferenceImage


class ImageProvider(Protocol):
    """生图适配器结构契约；调用方不需要知道厂商线上格式。"""

    def __call__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        prompt: str,
        size: str,
        count: int,
        reference: ReferenceImage | None,
        references: tuple[ReferenceImage, ...],
        reference_field: str,
        quality: str,
        background: str,
    ) -> list[GeneratedImage]: ...


PROVIDERS: dict[str, ImageProvider] = {
    "openai": openai.generate,
    "gemini": gemini.generate,
    **{
        name: partial(json_images.generate, name)
        for name in ("qwen_image", "seedream", "siliconflow")
    },
}


def generate_images(
    protocol: str,
    *,
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    size: str,
    count: int = 1,
    reference: ReferenceImage | None = None,
    references: list[ReferenceImage] | tuple[ReferenceImage, ...] = (),
    reference_field: str = "image",
    quality: str = "auto",
    background: str = "auto",
) -> list[GeneratedImage]:
    """通过统一输入契约校验后路由到厂商适配器；单次调用只发送一次生图请求，不隐式拆单或重试。"""
    provider = PROVIDERS.get(protocol)
    if provider is None:
        raise ProviderError("当前生图渠道的协议不受支持。")
    images = ((reference,) if reference is not None else ()) + tuple(references)
    limit = min(MAX_REFERENCES, CAPABILITIES[protocol].max_references)
    if len(images) > limit:
        raise ProviderError(f"该协议最多支持 {limit} 张参考图，不会丢弃多余图片。")
    if sum(len(image.data) for image in images) > MAX_REFERENCE_BYTES:
        raise ProviderError("参考图总大小不能超过 40 MB。")
    if type(count) is not int or not 1 <= count <= 10:
        raise ProviderError("单次生成张数必须在 1 至 10 张之间。")
    if quality not in {"auto", "low", "medium", "high"} or background not in {
        "auto",
        "opaque",
        "transparent",
    }:
        raise ProviderError("质量或背景设置无效。")
    validate_model_capabilities(
        protocol,
        max_images=count,
        supports_reference=bool(images),
        quality_options=[] if quality == "auto" else [quality],
        background_options=[] if background == "auto" else [background],
        sizes=[size],
    )
    if images and (
        reference_field not in {"image", "image[]"}
        or any(
            not image.data
            or len(image.data) > MAX_IMAGE_BYTES
            or image.content_type not in REFERENCE_TYPES
            for image in images
        )
    ):
        raise ProviderError("参考图或渠道的参考图字段配置无效。")
    if images and protocol == "qwen_image" and len(images[0].data) > 10 * 1024 * 1024:
        raise ProviderError("千问参考图不能超过 10 MB。")
    return provider(
        base_url=base_url,
        api_key=api_key,
        model=model,
        prompt=prompt,
        size=size,
        count=count,
        reference=images[0] if images else None,
        references=images,
        reference_field=reference_field,
        quality=quality,
        background=background,
    )
