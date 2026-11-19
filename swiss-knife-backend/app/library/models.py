"""素材库持久化模型；与七天任务数据分离，供目录、收藏、私人素材和配方共用。"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.database import Base, UTCDateTime, utc_now


class LibrarySource(Base):
    """提示词订阅源；同步租约存入数据库，Web 与 Worker 可共同安全调度。"""

    __tablename__ = "library_sources"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2000))
    homepage: Mapped[str] = mapped_column(String(2000), default="")
    enabled: Mapped[bool] = mapped_column(default=True)
    built_in: Mapped[bool] = mapped_column(default=False)
    sync_interval_hours: Mapped[int] = mapped_column(Integer, default=24)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    next_sync_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_error: Mapped[str] = mapped_column(String(500), default="")
    sync_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    sync_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CatalogItem(Base):
    """可公开发布的提示词目录；来源与版本字段用于归属和后续重复导入。"""

    __tablename__ = "library_catalog_items"
    __table_args__ = (Index("library_catalog_status_category", "status", "category"),)

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40))
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    search_text: Mapped[str] = mapped_column(Text, default="")
    prompt: Mapped[str] = mapped_column(Text)
    fields: Mapped[list[dict]] = mapped_column(JSON, default=list)
    requires_reference: Mapped[bool] = mapped_column(default=False)
    cover_url: Mapped[str] = mapped_column(String(2000), default="")
    cover_kind: Mapped[str] = mapped_column(String(20), default="illustration")
    source_name: Mapped[str] = mapped_column(String(120), default="折光原创")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    author: Mapped[str] = mapped_column(String(200), default="")
    license: Mapped[str] = mapped_column(String(180), default="")
    source_id: Mapped[str] = mapped_column(String(250), default="")
    source_revision: Mapped[str] = mapped_column(String(120), default="")
    subscription_id: Mapped[str | None] = mapped_column(
        ForeignKey("library_sources.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # available 表示上游仍提供条目，status 仅记录管理员是否隐藏；同步不会改写后者。
    available: Mapped[bool] = mapped_column(default=True)
    images: Mapped[list[dict]] = mapped_column(JSON, default=list)
    reference_images: Mapped[list[dict]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="published")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CatalogFavorite(Base):
    """个人收藏关系；联合主键保证同一用户对同一条目只保留一条。"""

    __tablename__ = "library_favorites"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[str] = mapped_column(
        ForeignKey("library_catalog_items.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class PersonalAsset(Base):
    """用户明确保存的长期私人参考图，仅记录容量与归属，路径由 UUID 派生。"""

    __tablename__ = "library_personal_assets"
    __table_args__ = (Index("library_assets_owner_created", "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="other")
    size_bytes: Mapped[int] = mapped_column(Integer)
    pose_document: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    image_revision: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CreativeRecipe(Base):
    """长期配方快照；删除关联素材后保留其 UUID，便于提示重新上传。"""

    __tablename__ = "library_recipes"
    __table_args__ = (Index("library_recipes_owner_created", "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[dict] = mapped_column(JSON)
    # 不建立到素材表的级联外键：删除素材后保留旧 ID，恢复配方时明确提示缺失。
    reference_asset_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    reference_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    reference_descriptions: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]"
    )
    required_reference_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    requires_reference: Mapped[bool] = mapped_column(default=False)
    template_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


LIBRARY_TABLES = (
    LibrarySource.__table__,
    CatalogItem.__table__,
    CatalogFavorite.__table__,
    PersonalAsset.__table__,
    CreativeRecipe.__table__,
)
