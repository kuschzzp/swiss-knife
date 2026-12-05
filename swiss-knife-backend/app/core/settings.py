"""由环境变量加载运行配置，集中校验密钥与公开请求边界。

敏感字段禁用 repr，避免配置对象被记录时输出密钥；开发环境可读取根目录
.env，部署时优先由容器环境变量提供配置。"""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.configuration import ConfigurationError
from app.core.paths import PROJECT_ROOT
from app.core.timeouts import DEFAULT_JOB_TIMEOUT_SECONDS, DEFAULT_QUEUE_TIMEOUT_SECONDS
from app.persistence.backends import DatabaseType, resolve_database_url


class Settings(BaseSettings):
    """集中声明环境配置及默认值，主密钥和初始密码禁止进入对象字符串表示。"""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    database_type: DatabaseType = Field(default="sqlite", validation_alias="DATABASE_TYPE")
    database_url: str = Field(
        default=f"sqlite:///{PROJECT_ROOT / 'swiss-knife-backend' / 'studio.sqlite3'}",
        validation_alias="DATABASE_URL",
        repr=False,
    )
    secret_key: str = Field(default="", validation_alias="STUDIO_SECRET_KEY", repr=False)
    channel_key: str = Field(default="", validation_alias="STUDIO_CHANNEL_KEY", repr=False)
    media_root: Path = Field(
        default=PROJECT_ROOT / "swiss-knife-backend" / "media", validation_alias="STUDIO_MEDIA_ROOT"
    )
    admin_username: str = Field(default="admin", validation_alias="STUDIO_ADMIN_USERNAME")
    admin_password: str = Field(default="", validation_alias="STUDIO_ADMIN_PASSWORD", repr=False)
    allowed_hosts: str = Field(
        default="localhost,127.0.0.1,[::1]", validation_alias="STUDIO_ALLOWED_HOSTS"
    )
    secure_cookies: bool = Field(default=False, validation_alias="STUDIO_SECURE_COOKIES")
    trust_proxy: bool = Field(default=False, validation_alias="STUDIO_TRUST_PROXY")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", validation_alias="STUDIO_LOG_LEVEL"
    )
    log_format: Literal["text", "json"] = Field(
        default="text", validation_alias="STUDIO_LOG_FORMAT"
    )
    log_color: Literal["auto", "always", "never"] = Field(
        default="auto", validation_alias="STUDIO_LOG_COLOR"
    )
    generation_timeout_seconds: int = Field(
        default=DEFAULT_JOB_TIMEOUT_SECONDS,
        ge=30,
        le=3600,
        validation_alias="STUDIO_GENERATION_TIMEOUT_SECONDS",
    )
    queue_timeout_seconds: int = Field(
        default=DEFAULT_QUEUE_TIMEOUT_SECONDS,
        ge=30,
        le=86400,
        validation_alias="STUDIO_QUEUE_TIMEOUT_SECONDS",
    )
    worker_concurrency: int = Field(default=5, ge=1, validation_alias="STUDIO_WORKER_CONCURRENCY")

    @field_validator("log_level", mode="before")
    @classmethod
    def normalized_log_level(cls, value):
        """允许环境变量写小写级别，非法值仍在启动时明确拒绝。"""
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("log_format", "log_color", mode="before")
    @classmethod
    def normalized_log_format(cls, value):
        """格式与颜色模式统一转成小写，非法值仍由各字段的枚举校验。"""
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("media_root")
    @classmethod
    def absolute_media_path(cls, path: Path) -> Path:
        """把相对媒体目录固定到项目根目录，避免 Web 与 Worker 工作目录不同导致文件丢失。"""
        return PROJECT_ROOT / path

    @property
    def host_names(self) -> list[str]:
        """解析受信任 Host 名称；空条目不参与允许列表。"""
        return [value.strip() for value in self.allowed_hosts.split(",") if value.strip()]

    def validate_runtime(self) -> None:
        """在启动时验证关键密钥与 Host 配置，尽早阻止无法安全运行的实例上线。"""
        from app.core.security import channel_cipher

        # 先检查所选数据库与地址一致；此步骤不创建引擎或连接远程数据库。
        resolve_database_url(self.database_type, self.database_url)
        if len(self.secret_key) < 32:
            raise ConfigurationError("STUDIO_SECRET_KEY", "主密钥不能为空，且至少需要32个字符。")
        if not self.host_names:
            raise ConfigurationError("STUDIO_ALLOWED_HOSTS", "至少需要配置一个允许访问的主机名。")
        try:
            channel_cipher(self.channel_key)
        except ValueError:
            raise ConfigurationError(
                "STUDIO_CHANNEL_KEY", "渠道加密密钥必须是有效的 Fernet 密钥。"
            ) from None
