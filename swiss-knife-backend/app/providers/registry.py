"""生图应用端口和适配器注册表；发送付费请求前统一校验协议硬上限。"""

import logging
from time import monotonic
from typing import Protocol

from app.core.logging import log_context, log_event
from app.core.timeouts import DEFAULT_JOB_TIMEOUT_SECONDS
from app.media.files import MAX_REFERENCE_BYTES, MAX_REFERENCES
from app.providers.adapters import gemini, openai
from app.providers.capabilities import (
    CAPABILITIES,
    validate_generation_options,
    validate_model_capabilities,
)
from app.providers.deadlines import generation_deadline
from app.providers.transport import MAX_IMAGE_BYTES, REFERENCE_TYPES
from app.providers.types import GeneratedImage, ProviderError, ReferenceImage

LOGGER = logging.getLogger(__name__)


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
    timeout_seconds: float = DEFAULT_JOB_TIMEOUT_SECONDS,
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
    validate_generation_options(size=size, count=count, quality=quality, background=background)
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
    started = monotonic()
    with generation_deadline(timeout_seconds), log_context(protocol=protocol, model=model):
        log_event(
            LOGGER,
            logging.INFO,
            "provider.generation_started",
            "开始调用生图适配器",
            requested_count=count,
            reference_count=len(images),
            size=size,
            quality=quality,
            background=background,
        )
        try:
            results = provider(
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
        except ProviderError as exc:
            log_event(
                LOGGER,
                logging.WARNING,
                "provider.generation_failed",
                "生图适配器未能返回确定成功结果",
                reason="provider_uncertain" if exc.uncertain else "provider_rejected",
                uncertain=exc.uncertain,
                error_type=type(exc).__name__,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        except Exception:
            log_event(
                LOGGER,
                logging.ERROR,
                "provider.generation_exception",
                "生图适配器发生未预期异常",
                exc_info=True,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        log_event(
            LOGGER,
            logging.INFO,
            "provider.generation_completed",
            "生图适配器已返回有效图片",
            generated_count=len(results),
            requested_count=count,
            duration_ms=round((monotonic() - started) * 1000, 2),
        )
        return results
