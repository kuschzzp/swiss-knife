"""素材来源应用服务：配置、跨进程同步租约及整份快照事务。"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.library.catalog import build_search_text
from app.library.models import CatalogFavorite, CatalogItem, LibrarySource
from app.library.schemas import SourceInput
from app.library.source_presets import REGISTRY_BASE, REGISTRY_HOME, SOURCE_PRESETS
from app.library.subscriptions import fetch_document, parse_document
from app.persistence.database import upsert_insert, utc_now

LOGGER = logging.getLogger(__name__)
LEASE_MINUTES = 5


@dataclass(frozen=True)
class SourceSnapshot:
    """联网时只持有纯配置快照，不让 ORM 惰性读取重新取得 SQLite 写锁。"""

    id: str
    name: str
    url: str
    homepage: str
    enabled: bool
    sync_interval_hours: int


def seed_sources(db: Session) -> None:
    """只登记七个订阅入口，不在启动事务内访问网络，也不覆盖管理员配置。"""
    for identifier, name in SOURCE_PRESETS:
        db.execute(
            upsert_insert(db, LibrarySource)
            .values(
                id=identifier,
                name=name,
                url=f"{REGISTRY_BASE}/{identifier}.json",
                homepage=REGISTRY_HOME,
                enabled=True,
                built_in=True,
                sync_interval_hours=24,
                next_sync_at=utc_now(),
            )
            .on_conflict_do_nothing()
        )


def source_record(db: Session, identifier: str, *, lock: bool = False) -> LibrarySource:
    """来源身份统一查找，避免各接口对不存在来源返回不同结果。"""
    query = select(LibrarySource).where(LibrarySource.id == identifier)
    source = db.scalar(query.with_for_update() if lock else query)
    if source is None:
        raise HTTPException(404, "素材来源不存在。")
    return source


def is_syncing(source: LibrarySource) -> bool:
    """过期租约可恢复，Worker 意外退出不会使来源永久卡在同步中。"""
    return bool(
        source.sync_token
        and source.sync_started_at
        and source.sync_started_at > utc_now() - timedelta(minutes=LEASE_MINUTES)
    )


def serialize_source(db: Session, source: LibrarySource) -> dict:
    """输出配置和同步状态；数量只统计最新快照仍提供的记录。"""
    count = (
        db.scalar(
            select(func.count())
            .select_from(CatalogItem)
            .where(CatalogItem.subscription_id == source.id, CatalogItem.available.is_(True))
        )
        or 0
    )
    return {
        "id": source.id,
        "name": source.name,
        "url": source.url,
        "homepage": source.homepage,
        "enabled": source.enabled,
        "built_in": source.built_in,
        "sync_interval_hours": source.sync_interval_hours,
        "item_count": count,
        "last_synced_at": source.last_synced_at.isoformat() if source.last_synced_at else None,
        "next_sync_at": source.next_sync_at.isoformat() if source.next_sync_at else None,
        "last_error": source.last_error,
        "syncing": is_syncing(source),
    }


def list_sources(db: Session) -> dict:
    """内置来源在前，自定义来源按名称排列，返回可直接用于管理列表的状态。"""
    return {
        "items": [
            serialize_source(db, source)
            for source in db.scalars(
                select(LibrarySource).order_by(LibrarySource.built_in.desc(), LibrarySource.name)
            )
        ]
    }


def create_source(db: Session, body: SourceInput) -> dict:
    """创建自定义订阅，首次调度立即到期；网络校验留给同步流程。"""
    if (db.scalar(select(func.count()).select_from(LibrarySource)) or 0) >= 100:
        raise HTTPException(409, "最多配置 100 个素材来源。")
    source = LibrarySource(id=f"custom-{uuid4().hex}", **body.model_dump(), next_sync_at=utc_now())
    db.add(source)
    db.commit()
    return serialize_source(db, source)


def update_source(db: Session, identifier: str, body: SourceInput) -> dict:
    """来源配置与快照同步互斥，避免把旧地址返回的数据写进刚编辑的新来源。"""
    source = source_record(db, identifier, lock=True)
    if is_syncing(source):
        raise HTTPException(409, "来源正在同步，请稍后再修改。")
    changed_url = source.url != body.url
    for field, value in body.model_dump().items():
        setattr(source, field, value)
    if not source.enabled or not source.sync_interval_hours:
        source.next_sync_at = None
    elif changed_url or source.next_sync_at is None:
        source.next_sync_at = utc_now()
    else:
        source.next_sync_at = utc_now() + timedelta(hours=source.sync_interval_hours)
    db.execute(
        update(CatalogItem)
        .where(CatalogItem.subscription_id == source.id)
        .values(source_name=source.name)
    )
    db.commit()
    return serialize_source(db, source)


def delete_source(db: Session, identifier: str) -> None:
    """删除自定义来源及其公共目录；内置来源通过关闭保留可恢复入口。"""
    source = source_record(db, identifier, lock=True)
    if source.built_in:
        raise HTTPException(409, "内置来源请使用关闭功能。")
    if is_syncing(source):
        raise HTTPException(409, "来源正在同步，请稍后再删除。")
    item_ids = select(CatalogItem.id).where(CatalogItem.subscription_id == identifier)
    db.execute(delete(CatalogFavorite).where(CatalogFavorite.item_id.in_(item_ids)))
    db.execute(delete(CatalogItem).where(CatalogItem.subscription_id == identifier))
    db.delete(source)
    db.commit()


def claim_sync(db: Session, identifier: str) -> tuple[SourceSnapshot, str]:
    """用条件 UPDATE 取得租约；提交后再联网，不持有 SQLite 写锁等待外部服务。"""
    source = source_record(db, identifier, lock=True)
    snapshot = SourceSnapshot(
        source.id,
        source.name,
        source.url,
        source.homepage,
        source.enabled,
        source.sync_interval_hours,
    )
    token = str(uuid4())
    now = utc_now()
    result = db.execute(
        update(LibrarySource)
        .where(
            LibrarySource.id == identifier,
            or_(
                LibrarySource.sync_token.is_(None),
                LibrarySource.sync_started_at.is_(None),
                LibrarySource.sync_started_at <= now - timedelta(minutes=LEASE_MINUTES),
            ),
        )
        .values(sync_token=token, sync_started_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "这个来源正在同步，请稍后刷新。")
    db.commit()
    return snapshot, token


def apply_snapshot(db: Session, source: SourceSnapshot, token: str, records: list[dict]) -> dict:
    """在单一事务内替换来源快照；保留管理员隐藏标记，上游移除项不再公开。"""
    # 重新读取并锁住来源，确认当前任务仍持有租约后才允许写入。
    db.expire_all()
    current = db.scalar(
        select(LibrarySource)
        .where(LibrarySource.id == source.id, LibrarySource.sync_token == token)
        .with_for_update()
    )
    if current is None:
        raise HTTPException(409, "本次同步已失效，请重新同步。")
    existing = {
        row.id: row
        for row in db.scalars(select(CatalogItem).where(CatalogItem.subscription_id == source.id))
    }
    previous = {key for key, row in existing.items() if row.available}
    incoming = {row["id"] for row in records}
    inserted = updated = 0
    for values in records:
        values = {**values, "search_text": build_search_text(CatalogItem(**values))}
        item = existing.get(values["id"])
        if item is None:
            db.add(CatalogItem(**values))
            inserted += 1
        else:
            for field, value in values.items():
                if field not in {"id", "status"}:
                    setattr(item, field, value)
            updated += 1
    for key in previous - incoming:
        existing[key].available = False
    now = utc_now()
    current.last_synced_at = now
    current.next_sync_at = (
        now + timedelta(hours=current.sync_interval_hours)
        if current.enabled and current.sync_interval_hours
        else None
    )
    current.last_error = ""
    current.sync_token = None
    current.sync_started_at = None
    db.commit()
    return {
        "inserted": inserted,
        "updated": updated,
        "removed": len(previous - incoming),
        "total": len(records),
        "source": serialize_source(db, current),
    }


def sync_source(db: Session, identifier: str) -> dict:
    """整份传输、解析成功后才更新目录；失败释放租约、记录简短原因并保留原数据。"""
    source, token = claim_sync(db, identifier)
    try:
        content = fetch_document(source.url)
        records = parse_document(content, source.id, source.name, source.homepage)
        return apply_snapshot(db, source, token, records)
    except Exception as exc:
        db.rollback()
        if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
            message = "来源连接超时，已保留上次同步内容。"
        elif isinstance(exc, (ValueError, TypeError, RecursionError)):
            message = "来源 JSON 格式或字段无效，已保留上次同步内容。"
        else:
            message = "来源同步失败，已保留上次同步内容。"
        now = utc_now()
        db.execute(
            update(LibrarySource)
            .where(
                LibrarySource.id == identifier,
                LibrarySource.sync_token == token,
            )
            .values(
                last_error=message,
                sync_token=None,
                sync_started_at=None,
                next_sync_at=now + timedelta(hours=1)
                if source.enabled and source.sync_interval_hours
                else None,
            )
        )
        db.commit()
        LOGGER.warning(
            "素材来源同步失败 source_id=%s error_type=%s", identifier, type(exc).__name__
        )
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, message) from None


def sync_due_sources(session_factory, *, limit: int = 1) -> int:
    """供后台调度调用；使用独立会话逐源同步，一处失败不阻塞其他来源。"""
    with session_factory() as db:
        identifiers = list(
            db.scalars(
                select(LibrarySource.id)
                .where(
                    LibrarySource.enabled.is_(True),
                    LibrarySource.sync_interval_hours > 0,
                    LibrarySource.next_sync_at <= utc_now(),
                    or_(
                        LibrarySource.sync_token.is_(None),
                        LibrarySource.sync_started_at.is_(None),
                        LibrarySource.sync_started_at
                        <= utc_now() - timedelta(minutes=LEASE_MINUTES),
                    ),
                )
                .order_by(LibrarySource.next_sync_at, LibrarySource.id)
                .limit(limit)
            )
        )
    for identifier in identifiers:
        with session_factory() as db:
            try:
                sync_source(db, identifier)
            except HTTPException:
                pass
    return len(identifiers)
