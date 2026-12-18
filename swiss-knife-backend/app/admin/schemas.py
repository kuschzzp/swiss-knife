"""后台输入契约：统一拒绝多余字段、规范空白，并在入库前校验协议和参数格式。"""

import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.providers import PROTOCOL_CHOICES

MAX_LIMIT = 2**31 - 1


class SettingsInput(BaseModel):
    """后台输入共同基类：拒绝额外字段并规范字符串空白。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_nul(cls, value):
        """后台所有字符串字段统一拒绝空字符。"""
        if isinstance(value, str) and "\0" in value:
            raise ValueError("输入不能包含空字符。")
        return value


class SystemConfigInput(SettingsInput):
    image_retention_days: int = Field(ge=1, le=365, strict=True)
    login_captcha_enabled: bool | None = Field(default=None, strict=True)
    register_captcha_enabled: bool | None = Field(default=None, strict=True)
    expected_version: int = Field(ge=1, strict=True)


class JobTemplateInput(SettingsInput):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="精选创作", min_length=1, max_length=40)
    prompt: str = Field(min_length=1, max_length=32000)


class ChannelConnection(SettingsInput):
    """渠道连接草稿；写入与目录预览共享地址、协议及密钥校验。"""

    protocol: str = "openai"
    base_url: str = Field(min_length=1, max_length=500)
    api_key: SecretStr | None = None

    @field_validator("base_url")
    @classmethod
    def valid_base_url(cls, value: str) -> str:
        """规范渠道地址并拒绝嵌入凭据、查询参数和控制字符，保留管理员配置的受信服务来源。"""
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
        """协议标识必须存在于统一注册能力列表。"""
        if value not in dict(PROTOCOL_CHOICES):
            raise ValueError("该生图渠道协议暂不支持。")
        return value

    @field_validator("api_key")
    @classmethod
    def valid_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        """使用 SecretStr 保存密钥输入，并约束可安全进入认证请求头的字符。"""
        if value is None:
            return None
        key = value.get_secret_value().strip()
        if len(key) > 4096 or any(not 33 <= ord(character) <= 126 for character in key):
            raise ValueError("API Key 包含不支持的字符，或超出长度限制。")
        return SecretStr(key)


class ChannelInput(ChannelConnection):
    """渠道完整写入契约；编辑留空密钥仅在原协议和来源保持时复用。"""

    name: str = Field(min_length=1, max_length=100)
    display_name: str = Field(default="", max_length=100)
    reference_field: Literal["image", "image[]"] = "image"
    enabled: bool = True
    priority: int = Field(default=0, ge=-MAX_LIMIT, le=MAX_LIMIT)


class ChannelDiscoveryInput(ChannelConnection):
    """不落库的模型目录预览，可显式关联正在编辑的已保存渠道。"""

    channel_id: int | None = Field(default=None, ge=1, le=MAX_LIMIT)


class ModelSettings(SettingsInput):
    """不含渠道 ID 的模型配置，供单条写入与渠道批量保存复用。"""

    name: str = Field(min_length=1, max_length=100)
    upstream_model: str = Field(min_length=1, max_length=150)
    sizes: list[str] = Field(min_length=1, max_length=20)
    max_images: int = Field(default=2, ge=1, le=10)
    enabled: bool = True
    is_default: bool = False
    supports_reference: bool = False
    quality_options: list[Literal["low", "medium", "high", "xhigh", "max"]] = Field(
        default_factory=list, max_length=5
    )
    background_options: list[Literal["opaque", "transparent"]] = Field(
        default_factory=list, max_length=2
    )
    output_formats: list[Literal["png", "webp", "jpeg"]] = Field(
        default_factory=lambda: ["png"], max_length=3
    )
    supports_output_compression: bool = False
    complexity_options: list[Literal["low", "medium", "high"]] = Field(
        default_factory=list, max_length=3
    )
    moderation_options: list[Literal["auto", "low"]] = Field(default_factory=list, max_length=2)
    supports_input_fidelity: bool = False
    supports_mask: bool = False
    supports_markup: bool = False
    supports_custom_size: bool = False
    max_references: int = Field(default=0, ge=0, le=16)

    @field_validator(
        "quality_options",
        "background_options",
        "output_formats",
        "complexity_options",
        "moderation_options",
    )
    @classmethod
    def unique_options(cls, value: list[str]) -> list[str]:
        """拒绝重复的能力选项，保证能力数据可直接比较。"""
        if len(set(value)) != len(value):
            raise ValueError("能力选项不能重复。")
        return value

    @field_validator("sizes")
    @classmethod
    def valid_sizes(cls, value: list[str]) -> list[str]:
        """尺寸只允许 auto 或正整数像素格式，拒绝重复项。"""
        if len(set(value)) != len(value) or any(
            re.fullmatch(r"auto|[1-9][0-9]{0,4}x[1-9][0-9]{0,4}", size) is None for size in value
        ):
            raise ValueError("请提供不重复的图片尺寸，例如 1024x1024 或 auto。")
        return value


class ModelInput(ModelSettings):
    """单模型写入命令，显式关联目标渠道。"""

    channel_id: int = Field(ge=1, le=MAX_LIMIT)


class ChannelModelsInput(SettingsInput):
    """模型新增、修改与显式删除统一提交；其他未提交模型继续仅停用。"""

    models: list[ModelSettings] = Field(max_length=2000)
    deleted_model_ids: list[Annotated[int, Field(ge=1, le=MAX_LIMIT)]] = Field(
        default_factory=list, max_length=2000
    )

    @field_validator("deleted_model_ids")
    @classmethod
    def distinct_deleted_models(cls, value):
        """删除清单只接受不重复的已保存模型编号。"""
        if len(set(value)) != len(value):
            raise ValueError("待删除的模型编号不能重复。")
        return value

    @field_validator("models")
    @classmethod
    def distinct_models(cls, value):
        """批量模型必须具备唯一上游 ID，且只能选择一个已启用默认模型。"""
        if len({model.upstream_model for model in value}) != len(value):
            raise ValueError("同一渠道的模型 ID 不能重复。")
        defaults = [model for model in value if model.is_default]
        if len(defaults) > 1 or any(not model.enabled for model in defaults):
            raise ValueError("请选择一个已启用模型作为默认模型。")
        return value


class TemplateInput(SettingsInput):
    """传统模板元数据写入契约；示例图片走独立文件接口。"""

    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=60)
    prompt: str = Field(min_length=1, max_length=32000)
    requires_reference: bool = False
    enabled: bool = True
    order: int = Field(default=0, ge=0, le=MAX_LIMIT)


class PolicyInput(SettingsInput):
    """零个人额度无免费份额，零全站额度暂停普通用户生成，均不表示无限制。"""

    daily_user_limit: int = Field(ge=0, le=MAX_LIMIT)
    daily_site_limit: int = Field(ge=0, le=MAX_LIMIT)


class PolicySaveInput(PolicyInput):
    """保存必须引用本次影响预览，防止以过期规则覆盖并发变更。"""

    preview_token: str = Field(min_length=1, max_length=128)


class UserVersionInput(SettingsInput):
    expected_version: int = Field(ge=1, le=MAX_LIMIT)


class UserStatusInput(UserVersionInput):
    is_active: bool
    reason: str = Field(default="", max_length=500)


class UserQuotaInput(UserVersionInput):
    daily_limit: int | None = Field(ge=0, le=MAX_LIMIT)
    expected_policy_version: int = Field(ge=1, le=MAX_LIMIT)
