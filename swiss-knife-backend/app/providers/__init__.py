"""业务层使用的生图协议稳定入口；具体厂商和 HTTP 策略封装在内部。"""

from app.providers.capabilities import CAPABILITIES, PROTOCOL_CHOICES, validate_model_capabilities
from app.providers.registry import generate_images
from app.providers.types import (
    GeneratedImage,
    GenerationResult,
    ProviderError,
    ProviderUncertain,
    ReferenceImage,
)

__all__ = [
    "generate_images",
    "GeneratedImage",
    "GenerationResult",
    "ProviderError",
    "ProviderUncertain",
    "ReferenceImage",
    "CAPABILITIES",
    "PROTOCOL_CHOICES",
    "validate_model_capabilities",
]
