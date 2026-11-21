"""灵感目录服务：来源启停、隐藏状态、分页检索、个人收藏与模板编辑。"""

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.library.models import CatalogFavorite, CatalogItem, LibrarySource
from app.library.references import reference_metadata
from app.library.schemas import CatalogRecord, CatalogUpdate
from app.library.templates import update_template_origin
from app.persistence.database import upsert_insert
from app.persistence.queries import literal_contains_pattern

PAGE_SIZE = 24
CATALOG_FIELDS = tuple(CatalogRecord.model_fields)


def recommendations(db: Session, user_id: int | None, limit: int = 6) -> dict:
    """随机取真实可见条目；游客不读取私人示例图，绝不使用固定占位案例兜底。"""
    rows = list(
        db.scalars(
            select(CatalogItem).where(*visible_conditions()).order_by(func.random()).limit(limit)
        )
    )
    favorites = (
        set(
            db.scalars(
                select(CatalogFavorite.item_id).where(
                    CatalogFavorite.user_id == user_id,
                    CatalogFavorite.item_id.in_([item.id for item in rows]),
                )
            )
        )
        if user_id is not None and rows
        else set()
    )
    items = [serialize_item(item, item.id in favorites) for item in rows]
    if user_id is None:
        for item in items:
            if item["cover_url"].startswith("/"):
                item["cover_url"] = ""
                item["images"] = []
    return {"items": items}


def build_search_text(item: CatalogRecord | CatalogItem) -> str:
    """统一新建、编辑与导入时的检索文本，避免字段更新后搜索索引过期。"""
    return " ".join([item.title, item.description, item.category, *item.tags])


def serialize_item(item: CatalogItem, favorite: bool = False) -> dict:
    """输出完整素材记录和当前用户的收藏状态，不将其他用户收藏混入响应。"""
    suggested, references = reference_metadata(item)
    return {
        **{field: getattr(item, field) for field in CATALOG_FIELDS},
        "favorite": favorite,
        "created_at": item.created_at.isoformat(),
        "subscription_id": item.subscription_id,
        "available": item.available,
        "images": item.images,
        "requires_reference": suggested,
        "reference_images": references,
    }


def visible_conditions():
    """列表、详情、收藏和参考图下载共用可见性，避免隐藏内容通过直链访问。"""
    enabled_source = select(LibrarySource.id).where(LibrarySource.enabled.is_(True))
    return (
        CatalogItem.status == "published",
        CatalogItem.available.is_(True),
        or_(CatalogItem.subscription_id.is_(None), CatalogItem.subscription_id.in_(enabled_source)),
    )


def item_query(user_id: int, *, admin: bool, status: str | None = None, favorites: bool = False):
    """集中构造可见性条件：普通用户只见已发布内容，管理员可按状态查询。"""
    query = select(CatalogItem)
    if not admin:
        query = query.where(*visible_conditions())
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
        query = query.where(
            or_(CatalogItem.source_name == source, CatalogItem.subscription_id == source)
        )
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
    """读取单条目录记录；普通用户无法通过猜测 ID 访问隐藏或停用来源。"""
    query = select(CatalogItem).where(CatalogItem.id == item_id)
    if not admin:
        query = query.where(*visible_conditions())
    item = db.scalar(query)
    if item is None:
        raise HTTPException(404, "素材不存在或已隐藏。")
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
    update_template_origin(db, item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "模板名称已存在，请使用其他名称。") from None
    return serialize_item(item)
