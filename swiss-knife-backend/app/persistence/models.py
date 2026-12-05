"""站点核心持久化模型与数据库完整性约束。

模型描述字段、关系和唯一性，不负责 HTTP 请求或渠道调用。配额、幂等请求
和单默认模型由数据库约束兜底，应用服务在相应事务内执行业务规则。"""

from datetime import date as CalendarDate
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.database import Base, UTCDateTime, utc_now


def default_sizes() -> list[str]:
    """为每个模型返回独立尺寸列表，避免多个 ORM 实例共享可变默认值。"""
    return ["1024x1024", "1536x1024", "1024x1536"]


class User(Base):
    """账号与角色信息；username_key 保存规范化后大小写无关的唯一身份。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(150))
    username_key: Mapped[str] = mapped_column(String(450), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    avatar_image: Mapped[str] = mapped_column(String(37), default="", server_default="")
    is_superuser: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class AuthSession(Base):
    """服务端登录会话，仅保存高熵 Cookie 的摘要与有效期。"""

    __tablename__ = "auth_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class AuthAttempt(Base):
    """按动作和来源地址摘要维护尝试窗口，防止暴力登录或批量注册。"""

    __tablename__ = "auth_attempts"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    count: Mapped[int] = mapped_column(default=0)


class Channel(Base):
    """一条生图渠道及其协议配置；密钥只存密文，优先级越大越优先执行。"""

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
    """渠道上的具体模型能力；同名上游模型可由多渠道承载，但每渠道只配置一次。"""

    __tablename__ = "image_models"
    __table_args__ = (
        UniqueConstraint("channel_id", "upstream_model", name="unique_model_per_channel"),
        CheckConstraint("max_images BETWEEN 1 AND 10", name="model_count_range"),
        Index(
            "single_default_image_model",
            "is_default",
            unique=True,
            postgresql_where=text("is_default"),
            sqlite_where=text("is_default = 1"),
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
    output_formats: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    supports_output_compression: Mapped[bool] = mapped_column(default=False)
    complexity_options: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    moderation_options: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    supports_input_fidelity: Mapped[bool] = mapped_column(default=False)
    supports_mask: Mapped[bool] = mapped_column(default=False)
    supports_markup: Mapped[bool] = mapped_column(default=False)
    supports_custom_size: Mapped[bool] = mapped_column(default=False)
    max_references: Mapped[int] = mapped_column(SmallInteger, default=8, server_default="8")
    max_images: Mapped[int] = mapped_column(SmallInteger, default=1)
    enabled: Mapped[bool] = mapped_column(default=True)
    is_default: Mapped[bool] = mapped_column(default=False)


class PromptTemplate(Base):
    """管理员自建提示词模板及示例图，与第三方来源订阅分别维护。"""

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
    """全站唯一的日配额配置行，数据库约束确保不能出现多套相互冲突的配置。"""

    __tablename__ = "studio_policy"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_studio_policy"),
        CheckConstraint("daily_user_limit >= 0 AND daily_site_limit >= 0", name="positive_limits"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    daily_user_limit: Mapped[int] = mapped_column(default=50)
    daily_site_limit: Mapped[int] = mapped_column(default=1000)


class DailyUsage(Base):
    """日期与 scope 唯一的额度账本，将已用和已预留数量分开核算。"""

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
    """一次用户生成请求的不可变输入快照和可变执行状态。

    request_id 在用户范围唯一；渠道名和模型名保存提交时快照，后续配置
    编辑不会改写历史记录。uncertain 保留未知执行结果，禁止当作失败重试。
    用户删除终态任务时清空个人输入并设置 deleted_at，只保留匿名统计字段。"""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="unique_user_job_request"),
        CheckConstraint("count BETWEEN 1 AND 10", name="job_count_range"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'uncertain')",
            name="valid_job_status",
        ),
        Index("job_status_created_idx", "status", "created_at"),
        Index("job_user_created_idx", "user_id", "created_at"),
    )

    class Status:
        """任务允许的离散状态，与数据库 CheckConstraint 及前端展示约定保持一致。"""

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
    output_format: Mapped[str] = mapped_column(String(8), default="png", server_default="png")
    output_compression: Mapped[int | None] = mapped_column(SmallInteger)
    complexity: Mapped[str | None] = mapped_column(String(8))
    moderation: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto")
    input_fidelity: Mapped[str | None] = mapped_column(String(8))
    reference_digest: Mapped[str] = mapped_column(String(64), default="")
    reference_extension: Mapped[str] = mapped_column(String(4), default="")
    reference_images: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default="[]")
    mask_extension: Mapped[str] = mapped_column(String(4), default="", server_default="")
    mask_digest: Mapped[str] = mapped_column(String(64), default="", server_default="")
    markup_extension: Mapped[str] = mapped_column(String(4), default="", server_default="")
    markup_digest: Mapped[str] = mapped_column(String(64), default="", server_default="")
    usage: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    actual: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    quota_date: Mapped[CalendarDate] = mapped_column(Date)
    quota_exempt: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default=Status.QUEUED)
    error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    # 用户删除后保留匿名统计行；前台、后台任务列表和图片接口都必须过滤此字段。
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    images: Mapped[list["GeneratedAsset"]] = relationship(
        order_by="GeneratedAsset.position", cascade="all, delete-orphan", passive_deletes=True
    )


class GeneratedAsset(Base):
    """已经安全落盘的任务图片元数据，同一任务内 position 唯一并决定展示顺序。"""

    __tablename__ = "generated_assets"
    __table_args__ = (UniqueConstraint("job_id", "position", name="unique_asset_position"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    extension: Mapped[str] = mapped_column(String(4))
    content_type: Mapped[str] = mapped_column(String(30))
