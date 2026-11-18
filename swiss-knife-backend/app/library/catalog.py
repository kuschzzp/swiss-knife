"""灵感目录应用服务：发布可见性、收藏、查询、整批导入及模板编辑事务。"""

import json
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.library.media import material_media
from app.library.models import CatalogFavorite, CatalogItem
from app.library.schemas import CatalogRecord, CatalogUpdate, ImportInput
from app.persistence.database import upsert_insert
from app.persistence.queries import literal_contains_pattern

PAGE_SIZE = 24
CATALOG_FIELDS = tuple(CatalogRecord.model_fields)


def build_search_text(item: CatalogRecord | CatalogItem) -> str:
    """统一新建、编辑与导入时的检索文本，避免字段更新后搜索索引过期。"""
    return " ".join([item.title, item.description, item.category, *item.tags])


def serialize_item(item: CatalogItem, favorite: bool = False) -> dict:
    """输出完整素材记录和当前用户的收藏状态，不将其他用户收藏混入响应。"""
    return {
        **{field: getattr(item, field) for field in CATALOG_FIELDS},
        "favorite": favorite,
        "created_at": item.created_at.isoformat(),
        **material_media(item.id),
    }


def item_query(user_id: int, *, admin: bool, status: str | None = None, favorites: bool = False):
    """集中构造可见性条件：普通用户只见已发布内容，管理员可按状态查询。"""
    query = select(CatalogItem)
    if not admin:
        query = query.where(CatalogItem.status == "published")
    elif status:
        query = query.where(CatalogItem.status == status)
    if favorites:
        query = query.join(CatalogFavorite, CatalogFavorite.item_id == CatalogItem.id).where(
            CatalogFavorite.user_id == user_id
        )
    return query


def list_items(
    db: Session,
    user_id: int,
    *,
    page: int = 1,
    q: str = "",
    category: str = "",
    source: str = "",
    favorites: bool = False,
    admin: bool = False,
    status: str | None = None,
) -> dict:
    """在同一可见性基础上构造搜索、分类计数和分页；转义 LIKE 通配符防止关键词改变检索语义。"""
    query = item_query(user_id, admin=admin, status=status, favorites=favorites)
    term = q.strip()
    if term:
        pattern = literal_contains_pattern(term)
        query = query.where(
            or_(
                *(
                    field.ilike(pattern, escape="\\")
                    for field in (
                        CatalogItem.title,
                        CatalogItem.description,
                        CatalogItem.prompt,
                        CatalogItem.source_name,
                        CatalogItem.author,
                        CatalogItem.search_text,
                    )
                )
            )
        )
    facets = db.execute(
        select(CatalogItem.category, func.count())
        .where(CatalogItem.id.in_(query.with_only_columns(CatalogItem.id)))
        .group_by(CatalogItem.category)
        .order_by(CatalogItem.category)
    ).all()
    sources = db.execute(
        select(CatalogItem.source_name, func.count())
        .where(CatalogItem.id.in_(query.with_only_columns(CatalogItem.id)))
        .group_by(CatalogItem.source_name)
        .order_by(CatalogItem.source_name)
    ).all()
    if category:
        query = query.where(CatalogItem.category == category)
    if source:
        query = query.where(CatalogItem.source_name == source)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(
        db.scalars(
            query.order_by(CatalogItem.created_at.desc(), CatalogItem.id)
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE + 1)
        )
    )
    favorites_for_page = (
        set(
            db.scalars(
                select(CatalogFavorite.item_id).where(
                    CatalogFavorite.user_id == user_id,
                    CatalogFavorite.item_id.in_([item.id for item in rows]),
                )
            )
        )
        if rows
        else set()
    )
    return {
        "items": [serialize_item(item, item.id in favorites_for_page) for item in rows[:PAGE_SIZE]],
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
        "next_page": page + 1 if len(rows) > PAGE_SIZE else None,
        "facets": {
            "categories": [{"name": name, "count": count} for name, count in facets],
            "sources": [{"name": name, "count": count} for name, count in sources],
        },
    }


def get_item(db: Session, item_id: str, *, admin: bool = False) -> CatalogItem:
    """读取单条目录记录；普通用户无法通过猜测 ID 访问待审核内容。"""
    item = db.get(CatalogItem, item_id)
    if item is None or not admin and item.status != "published":
        raise HTTPException(404, "素材不存在或尚未发布。")
    return item


def favorite_item(db: Session, user_id: int, item_id: str, enabled: bool) -> dict:
    """以用户与条目的联合主键实现幂等收藏，取消收藏也可重复调用。"""
    get_item(db, item_id)
    if enabled:
        db.execute(
            upsert_insert(db, CatalogFavorite)
            .values(user_id=user_id, item_id=item_id)
            .on_conflict_do_nothing()
        )
    else:
        existing = db.get(CatalogFavorite, (user_id, item_id))
        if existing:
            db.delete(existing)
    db.commit()
    return {"favorite": enabled}


def upsert_catalog_records(
    db: Session, records: list, source_revision: str = "", insert_only: bool = False
) -> dict:
    """先校验整批，再逐条写入并 flush；事务提交由调用方控制，种子模式仅补缺失项。"""
    validated = [
        row if isinstance(row, CatalogRecord) else CatalogRecord.model_validate(row)
        for row in records
    ]
    if len({row.id for row in validated}) != len(validated):
        raise ValueError("导入条目 ID 不能重复。")
    # 全量内置素材一次读取已有记录，避免启动时每个案例触发一次SELECT和自动flush。
    existing = (
        {
            item.id: item
            for item in db.scalars(
                select(CatalogItem)
                .where(CatalogItem.id.in_([row.id for row in validated]))
                .with_for_update()
            )
        }
        if validated
        else {}
    )
    counts = {"inserted": 0, "updated": 0, "skipped": 0}
    for row in validated:
        current = existing.get(row.id)
        if current is not None and insert_only:
            counts["skipped"] += 1
            continue
        fields = row.model_dump()
        fields["search_text"] = build_search_text(row)
        if source_revision:
            fields["source_revision"] = source_revision[:120]
        if current is None:
            db.add(CatalogItem(**fields))
            counts["inserted"] += 1
        else:
            for key, value in fields.items():
                if key != "id":
                    setattr(current, key, value)
            counts["updated"] += 1
    db.flush()
    return counts


def seed_catalog(db: Session) -> None:
    """加载受控种子并仅插入缺失 ID，启动不会覆盖管理员的编辑、发布或撤回状态。"""
    path = Path(__file__).with_name("seeds.json")
    if not path.is_file():
        return
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) > 10000:
        raise RuntimeError("Library seed data must be an array of at most 10000 records.")
    # 只移除上一版精确列出的内置示意案例；管理员自加目录、私人素材和配方不在范围内。
    retired = json.loads(Path(__file__).with_name("retired-materials.json").read_text())
    db.execute(delete(CatalogItem).where(CatalogItem.id.in_(retired)))
    upsert_catalog_records(db, raw, insert_only=True)


def update_item(db: Session, item_id: str, body: CatalogUpdate) -> dict:
    """合并局部修改后校验完整模板，再一次性提交。

    只校验输入字段会漏掉提示词占位符与字段定义的相互约束，因此更新必须
    将旧记录和显式提交的字段合并后，重新通过 CatalogRecord 校验。
    """
    item = get_item(db, item_id, admin=True)
    previous = {key: getattr(item, key) for key in CatalogRecord.model_fields}
    try:
        validated = CatalogRecord.model_validate(
            {**previous, **body.model_dump(exclude_unset=True)}
        )
    except ValidationError:
        raise HTTPException(422, "请检查素材字段、变量与来源信息。") from None
    for key, value in validated.model_dump().items():
        if key != "id":
            setattr(item, key, value)
    item.search_text = build_search_text(item)
    db.commit()
    return serialize_item(item)


def import_items(db: Session, body: ImportInput) -> dict:
    """整批导入为待审核草稿；管理员明确发布前不会对普通用户可见。"""
    records = [record.model_copy(update={"status": "draft"}) for record in body.records]
    counts = upsert_catalog_records(db, records)
    db.commit()
    return {**counts, "source": body.source, "status": "draft"}
