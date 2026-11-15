"""Validated administration commands; no database or request dependencies."""
import re
from typing import Literal
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from ..providers import PROTOCOL_CHOICES

MAX_LIMIT = 2**31 - 1


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_nul(cls, value):
        if isinstance(value, str) and "\0" in value:
            raise ValueError("输入不能包含空字符。")
        return value


class ChannelInput(SettingsInput):
    name: str = Field(min_length=1, max_length=100)
    protocol: str = "openai"
    base_url: str = Field(min_length=1, max_length=500)
    reference_field: Literal["image", "image[]"] = "image"
    enabled: bool = True
    priority: int = Field(default=0, ge=-MAX_LIMIT, le=MAX_LIMIT)
    api_key: SecretStr | None = None

    @field_validator("base_url")
    @classmethod
    def valid_base_url(cls, value: str) -> str:
        try:
            url = urlsplit(value)
            port = url.port
        except ValueError:
            raise ValueError("请输入有效的 HTTP(S) 地址。") from None
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or any(character in value for character in "?#\\")
            or any(character.isspace() or ord(character) < 32 for character in value)
            or port == 0
        ):
            raise ValueError("请输入有效的 HTTP(S) 地址。")
        return value.rstrip("/")

    @field_validator("protocol")
    @classmethod
    def known_protocol(cls, value: str) -> str:
        if value not in dict(PROTOCOL_CHOICES):
            raise ValueError("该生图渠道协议暂不支持。")
        return value

    @field_validator("api_key")
    @classmethod
    def valid_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        key = value.get_secret_value().strip()
        if len(key) > 4096 or any(not 33 <= ord(character) <= 126 for character in key):
            raise ValueError("API Key 包含不支持的字符，或超出长度限制。")
        return SecretStr(key)


class ModelSettings(SettingsInput):
    name: str = Field(min_length=1, max_length=100)
    upstream_model: str = Field(min_length=1, max_length=150)
    sizes: list[str] = Field(min_length=1, max_length=20)
    max_images: int = Field(default=1, ge=1, le=10)
    enabled: bool = True
    is_default: bool = False
    supports_reference: bool = False
    quality_options: list[Literal["low", "medium", "high"]] = Field(default_factory=list, max_length=3)
    background_options: list[Literal["opaque", "transparent"]] = Field(default_factory=list, max_length=2)

    @field_validator("quality_options", "background_options")
    @classmethod
    def unique_options(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("能力选项不能重复。")
        return value

    @field_validator("sizes")
    @classmethod
    def valid_sizes(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(
            re.fullmatch(r"auto|[1-9][0-9]{0,4}x[1-9][0-9]{0,4}", size) is None for size in value
        ):
            raise ValueError("请提供不重复的图片尺寸，例如 1024x1024 或 auto。")
        return value


class ModelInput(ModelSettings):
    channel_id: int = Field(ge=1, le=MAX_LIMIT)


class ChannelModelsInput(SettingsInput):
    models: list[ModelSettings] = Field(max_length=2000)

    @field_validator("models")
    @classmethod
    def distinct_models(cls, value):
        if len({model.upstream_model for model in value}) != len(value):
            raise ValueError("同一渠道的模型 ID 不能重复。")
        defaults = [model for model in value if model.is_default]
        if len(defaults) > 1 or any(not model.enabled for model in defaults):
            raise ValueError("请选择一个已启用模型作为默认模型。")
        return value


class TemplateInput(SettingsInput):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=60)
    prompt: str = Field(min_length=1, max_length=5000)
    requires_reference: bool = False
    enabled: bool = True
    order: int = Field(default=0, ge=0, le=MAX_LIMIT)


class PolicyInput(SettingsInput):
    daily_user_limit: int = Field(ge=0, le=MAX_LIMIT)
    daily_site_limit: int = Field(ge=0, le=MAX_LIMIT)
