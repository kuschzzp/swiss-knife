"""订阅来源、目录与私人配方的输入契约；远程提示词只作为普通文本处理。"""

import re
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ASSET_KIND = Literal["person", "product", "scene", "style", "other"]
STATUS = Literal["published", "hidden"]
MAX_FIELDS = 24


class StrictInput(BaseModel):
    """素材输入共同基类：拒绝额外字段、规范空白并拒绝空字符。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def no_nul(cls, value):
        """在字符串进入模板或持久化之前拒绝空字符。"""
        if isinstance(value, str) and "\0" in value:
            raise ValueError("不支持空字符。")
        return value


def validate_web_url(value: str) -> str:
    """目录只接受 HTTPS；拒绝嵌入凭据、控制字符和非法端口。"""
    if not value:
        return value
    try:
        url = urlsplit(value)
        valid = (
            url.scheme == "https"
            and url.hostname
            and not url.username
            and not url.password
            and url.port != 0
        )
    except ValueError:
        valid = False
    if not valid or any(char.isspace() or ord(char) < 32 for char in value):
        raise ValueError("请使用安全的 HTTPS 来源地址。")
    return value


class TemplateField(StrictInput):
    """可填变量定义；字段仅参与惰性文本替换，不解释为脚本。"""

    key: str = Field(min_length=1, max_length=60, pattern=r"^[\w.-]+$")
    label: str = Field(min_length=1, max_length=100)
    type: Literal["text", "select", "textarea"] = "text"
    default: str = Field(default="", max_length=1000)
    options: list[str] = Field(default_factory=list, max_length=30)
    required: bool = False

    @field_validator("options")
    @classmethod
    def valid_options(cls, values):
        """约束选项唯一性、非空和长度，防止无效选择字段进入目录。"""
        if len(set(values)) != len(values) or any(
            not value or len(value) > 200 for value in values
        ):
            raise ValueError("选项必须不重复且长度合理。")
        return values

    @model_validator(mode="after")
    def select_default(self):
        """选择型字段必须提供选项，非空默认值必须属于选项。"""
        if self.type == "select" and (
            not self.options or self.default and self.default not in self.options
        ):
            raise ValueError("选择字段需要选项，默认值须在选项中。")
        return self


class CatalogWrite(StrictInput):
    """完整目录字段契约，订阅同步与后台更新合并共同使用。"""

    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=2000)
    category: str = Field(min_length=1, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=30)
    prompt: str = Field(min_length=1, max_length=32000)
    fields: list[TemplateField] = Field(default_factory=list, max_length=MAX_FIELDS)
    requires_reference: bool = False
    cover_url: str = Field(default="", max_length=2000)
    cover_kind: Literal["illustration", "example"] = "illustration"
    source_name: str = Field(default="折光原创", min_length=1, max_length=120)
    source_url: str = Field(default="", max_length=2000)
    author: str = Field(default="", max_length=200)
    license: str = Field(default="", max_length=180)
    source_id: str = Field(default="", max_length=250)
    source_revision: str = Field(default="", max_length=120)
    status: STATUS = "published"

    @field_validator("cover_url")
    @classmethod
    def valid_cover(cls, value):
        """封面使用 HTTPS 或服务端生成的模板示例入口，不接受任意本地路径。"""
        if re.fullmatch(
            r"/api/templates/[1-9][0-9]*/(?:example|media/[0-9a-f]{32}\.(?:png|jpg|webp))/", value
        ):
            return value
        return validate_web_url(value)

    @field_validator("source_url")
    @classmethod
    def valid_source(cls, value):
        """原始来源只允许安全 HTTPS 地址。"""
        return validate_web_url(value)

    @field_validator("tags")
    @classmethod
    def valid_tags(cls, values):
        """标签必须唯一、非空并限制长度，不允许空字符。"""
        if len(set(values)) != len(values) or any(
            not tag or len(tag) > 60 or "\0" in tag for tag in values
        ):
            raise ValueError("标签必须不重复且不超过60字符。")
        return values

    @model_validator(mode="after")
    def valid_variables(self):
        """字段名不允许重复；提示词引用的每个占位符都必须有对应表单定义。"""
        keys = [field.key for field in self.fields]
        if len(keys) != len(set(keys)):
            raise ValueError("模板变量不能重复。")
        placeholders = set(re.findall(r"\{\{\s*([\w.-]+)\s*\}\}", self.prompt))
        if not placeholders <= set(keys):
            raise ValueError("提示词中的变量必须配置对应字段。")
        return self


class CatalogRecord(CatalogWrite):
    """包含稳定 ID 的完整目录契约，用于可重复导入。"""

    id: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$")


class SourceInput(StrictInput):
    """管理员订阅配置；0 关闭定时更新，启停另外控制前台是否展示。"""

    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=2000)
    homepage: str = Field(default="", max_length=2000)
    enabled: bool = True
    sync_interval_hours: int = Field(default=24, ge=0, le=720)

    @field_validator("url", "homepage")
    @classmethod
    def valid_url(cls, value):
        """配置只接受 HTTPS；连接阶段还会校验公网地址并固定 DNS 结果。"""
        return validate_web_url(value)


class RecipeOptions(StrictInput):
    """可重用的生成设置快照；恢复时仍需根据当前模型能力归一化。"""

    model: str = Field(min_length=1, max_length=150)
    size: str = Field(
        min_length=1, max_length=24, pattern=r"^(auto|[1-9][0-9]{0,4}x[1-9][0-9]{0,4})$"
    )
    count: int = Field(default=1, ge=1, le=10)
    quality: Literal["auto", "low", "medium", "high", "xhigh", "max"] = "auto"
    background: Literal["auto", "opaque", "transparent"] = "auto"
    output_format: Literal["png", "webp", "jpeg"] = "png"
    output_compression: int | None = Field(default=None, ge=0, le=100)
    complexity: Literal["low", "medium", "high"] | None = None
    moderation: Literal["auto", "low"] = "auto"
    input_fidelity: Literal["high", "low"] | None = None


class RecipeInput(StrictInput):
    """私人配方写入命令；引用的素材还需要服务层核对所有权。"""

    name: str = Field(min_length=1, max_length=120)
    prompt: str = Field(min_length=1, max_length=32000)
    options: RecipeOptions
    reference_asset_id: UUID | None = None
    reference_asset_ids: list[UUID] | None = Field(default=None, max_length=16)
    reference_descriptions: list[str] = Field(default_factory=list, max_length=16)
    required_reference_count: int | None = Field(default=None, ge=0, le=16)
    requires_reference: bool = False
    template_id: str | None = Field(default=None, max_length=120)
    values: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def ordered_references(self):
        """新旧字段并存时须指向同一首图；说明按图片顺序保存且限制体积。"""
        ids = self.reference_asset_ids
        if (
            ids is not None
            and self.reference_asset_id
            and (not ids or ids[0] != self.reference_asset_id)
        ):
            raise ValueError("新旧参考图字段的首图不一致。")
        count = len(ids) if ids is not None else int(self.reference_asset_id is not None)
        required = self.required_reference_count
        if required is not None and required < max(count, int(self.requires_reference)):
            raise ValueError("配方需要的参考图数量不能少于已保存的图片数量。")
        count = required if required is not None else max(count, int(self.requires_reference))
        if self.reference_descriptions and len(self.reference_descriptions) != count:
            raise ValueError("参考图说明必须与参考图数量一致。")
        if any(len(value) > 1000 or "\0" in value for value in self.reference_descriptions):
            raise ValueError("每张参考图说明不能超过1000字符或包含空字符。")
        return self

    @field_validator("values")
    @classmethod
    def bounded_values(cls, values):
        """限制配方变量数量、键名和内容长度，保持与模板字段契约一致。"""
        if len(values) > MAX_FIELDS or any(
            not re.fullmatch(r"[\w.-]{1,60}", key) or len(value) > 1000 or "\0" in value
            for key, value in values.items()
        ):
            raise ValueError("配方变量过多或超出长度限制。")
        return values


class CatalogUpdate(StrictInput):
    """局部更新命令；只合并显式提供的字段，随后校验完整记录。"""

    title: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=30)
    prompt: str | None = Field(default=None, min_length=1, max_length=32000)
    fields: list[TemplateField] | None = Field(default=None, max_length=MAX_FIELDS)
    requires_reference: bool | None = None
    cover_url: str | None = Field(default=None, max_length=2000)
    cover_kind: Literal["illustration", "example"] | None = None
    source_name: str | None = Field(default=None, min_length=1, max_length=120)
    source_url: str | None = Field(default=None, max_length=2000)
    author: str | None = Field(default=None, max_length=200)
    license: str | None = Field(default=None, max_length=180)
    source_id: str | None = Field(default=None, max_length=250)
    source_revision: str | None = Field(default=None, max_length=120)
    status: STATUS | None = None
