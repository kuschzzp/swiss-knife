from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    database_url: str = Field(
        default=f"sqlite:///{PROJECT_ROOT / 'backend' / 'studio.sqlite3'}", validation_alias="DATABASE_URL"
    )
    secret_key: str = Field(default="", validation_alias="STUDIO_SECRET_KEY", repr=False)
    channel_key: str = Field(default="", validation_alias="STUDIO_CHANNEL_KEY", repr=False)
    media_root: Path = Field(default=PROJECT_ROOT / "backend" / "media", validation_alias="STUDIO_MEDIA_ROOT")
    admin_username: str = Field(default="admin", validation_alias="STUDIO_ADMIN_USERNAME")
    admin_password: str = Field(default="", validation_alias="STUDIO_ADMIN_PASSWORD", repr=False)
    allowed_hosts: str = Field(default="localhost,127.0.0.1,[::1]", validation_alias="STUDIO_ALLOWED_HOSTS")
    secure_cookies: bool = Field(default=False, validation_alias="STUDIO_SECURE_COOKIES")
    trust_proxy: bool = Field(default=False, validation_alias="STUDIO_TRUST_PROXY")

    @field_validator("media_root")
    @classmethod
    def absolute_media_path(cls, path: Path) -> Path:
        return PROJECT_ROOT / path

    @property
    def host_names(self) -> list[str]:
        return [value.strip() for value in self.allowed_hosts.split(",") if value.strip()]

    def validate_runtime(self) -> None:
        from .secrets import channel_cipher

        if len(self.secret_key) < 32:
            raise RuntimeError("STUDIO_SECRET_KEY must have at least 32 characters.")
        if not self.host_names:
            raise RuntimeError("STUDIO_ALLOWED_HOSTS must contain at least one hostname.")
        channel_cipher(self.channel_key)
