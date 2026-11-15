from datetime import date as CalendarDate, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, SmallInteger, String,
    Text, UniqueConstraint, Uuid, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UTCDateTime, utc_now


def default_sizes() -> list[str]:
    return ["1024x1024", "1536x1024", "1024x1536"]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(150))
    username_key: Mapped[str] = mapped_column(String(450), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_superuser: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class AuthAttempt(Base):
    __tablename__ = "auth_attempts"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    count: Mapped[int] = mapped_column(default=0)


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    protocol: Mapped[str] = mapped_column(String(32), default="openai")
    base_url: Mapped[str] = mapped_column(String(500))
    api_key_ciphertext: Mapped[str] = mapped_column(Text, default="")
    reference_field: Mapped[str] = mapped_column(String(10), default="image")
    enabled: Mapped[bool] = mapped_column(default=True)
    priority: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ImageModel(Base):
    __tablename__ = "image_models"
    __table_args__ = (
        UniqueConstraint("channel_id", "upstream_model", name="unique_model_per_channel"),
        CheckConstraint("max_images BETWEEN 1 AND 10", name="model_count_range"),
        Index(
            "single_default_image_model", "is_default", unique=True,
            postgresql_where=text("is_default"), sqlite_where=text("is_default = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="RESTRICT"))
    channel: Mapped[Channel] = relationship()
    name: Mapped[str] = mapped_column(String(100))
    upstream_model: Mapped[str] = mapped_column(String(150))
    supports_reference: Mapped[bool] = mapped_column(default=False)
    sizes: Mapped[list[str]] = mapped_column(JSON, default=default_sizes)
    quality_options: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    background_options: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    max_images: Mapped[int] = mapped_column(SmallInteger, default=1)
    enabled: Mapped[bool] = mapped_column(default=True)
    is_default: Mapped[bool] = mapped_column(default=False)


class PromptTemplate(Base):
    __tablename__ = "prompt_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str] = mapped_column(String(60))
    prompt: Mapped[str] = mapped_column(Text)
    requires_reference: Mapped[bool] = mapped_column(default=False)
    enabled: Mapped[bool] = mapped_column(default=True)
    order: Mapped[int] = mapped_column(default=0)
    example_image: Mapped[str] = mapped_column(String(100), default="", server_default="")


class StudioPolicy(Base):
    __tablename__ = "studio_policy"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_studio_policy"),
        CheckConstraint("daily_user_limit >= 0 AND daily_site_limit >= 0", name="positive_limits"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    daily_user_limit: Mapped[int] = mapped_column(default=50)
    daily_site_limit: Mapped[int] = mapped_column(default=1000)


class DailyUsage(Base):
    __tablename__ = "daily_usage"
    __table_args__ = (
        UniqueConstraint("date", "scope", name="unique_daily_usage_scope"),
        CheckConstraint("used >= 0 AND reserved >= 0", name="nonnegative_daily_usage"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[CalendarDate] = mapped_column(Date)
    scope: Mapped[str] = mapped_column(String(60))
    used: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="unique_user_job_request"),
        CheckConstraint("count BETWEEN 1 AND 10", name="job_count_range"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'uncertain')", name="valid_job_status"
        ),
        Index("job_status_created_idx", "status", "created_at"),
        Index("job_user_created_idx", "user_id", "created_at"),
    )

    class Status:
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        UNCERTAIN = "uncertain"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    user: Mapped[User] = relationship()
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    channel: Mapped[Channel | None] = relationship()
    channel_name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    request_id: Mapped[UUID] = mapped_column(Uuid)
    model_id: Mapped[int] = mapped_column(Integer)
    model_name: Mapped[str] = mapped_column(String(100))
    upstream_model: Mapped[str] = mapped_column(String(150))
    prompt: Mapped[str] = mapped_column(Text)
    size: Mapped[str] = mapped_column(String(24))
    count: Mapped[int] = mapped_column(SmallInteger)
    quality: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto")
    background: Mapped[str] = mapped_column(String(12), default="auto", server_default="auto")
    reference_digest: Mapped[str] = mapped_column(String(64), default="")
    reference_extension: Mapped[str] = mapped_column(String(4), default="")
    quota_date: Mapped[CalendarDate] = mapped_column(Date)
    quota_exempt: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default=Status.QUEUED)
    error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    images: Mapped[list["GeneratedAsset"]] = relationship(
        order_by="GeneratedAsset.position", cascade="all, delete-orphan", passive_deletes=True
    )


class GeneratedAsset(Base):
    __tablename__ = "generated_assets"
    __table_args__ = (UniqueConstraint("job_id", "position", name="unique_asset_position"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    extension: Mapped[str] = mapped_column(String(4))
    content_type: Mapped[str] = mapped_column(String(30))
