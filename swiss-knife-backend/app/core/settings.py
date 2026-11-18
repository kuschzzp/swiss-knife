"""由环境变量加载运行配置，集中校验密钥与公开请求边界。

敏感字段禁用 repr，避免配置对象被记录时输出密钥；开发环境可读取根目录
.env，部署时优先由容器环境变量提供配置。"""

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """集中声明环境配置及默认值，主密钥和初始密码禁止进入对象字符串表示。"""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    database_url: str = Field(
        default=f"sqlite:///{PROJECT_ROOT / 'swiss-knife-backend' / 'studio.sqlite3'}",
        validation_alias="DATABASE_URL",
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

        if len(self.secret_key) < 32:
            raise RuntimeError("STUDIO_SECRET_KEY must have at least 32 characters.")
        if not self.host_names:
            raise RuntimeError("STUDIO_ALLOWED_HOSTS must contain at least one hostname.")
        channel_cipher(self.channel_key)
