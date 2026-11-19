"""管理员素材管理：来源订阅、同步状态以及单条隐藏/恢复；无待审核流程。"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.library import catalog, sources
from app.library.routes.dependencies import Account, Db, ItemId, mutation
from app.library.schemas import STATUS, CatalogUpdate, SourceInput

router = APIRouter()


@router.get("/items/")
def admin_items(
    db: Db,
    user: Account,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str, Query(max_length=200)] = "",
    category: Annotated[str, Query(max_length=40)] = "",
    source: Annotated[str, Query(max_length=120)] = "",
    status: STATUS | None = None,
):
    """后台可查看全部条目，也可筛选隐藏项或指定来源。"""
    return catalog.list_items(
        db,
        user.id,
        page=page,
        q=q,
        category=category,
        source=source,
        admin=True,
        status=status,
    )


@router.get("/items/{item_id}/")
def admin_detail(item_id: ItemId, db: Db):
    """后台允许预览隐藏内容；管理员身份由外层路由统一校验。"""
    return catalog.serialize_item(catalog.get_item(db, item_id, admin=True))


@router.put("/items/{item_id}/", dependencies=mutation)
def admin_update(item_id: ItemId, body: CatalogUpdate, db: Db):
    """保存目录编辑或隐藏/恢复标记，后续同步不会覆盖隐藏标记。"""
    return catalog.update_item(db, item_id, body)


@router.get("/sources/")
def source_list(db: Db):
    """读取全站来源配置、条目数量和同步结果。"""
    return sources.list_sources(db)


@router.post("/sources/", status_code=201, dependencies=mutation)
def source_create(body: SourceInput, db: Db):
    """新增标准 JSON 订阅；首次后台调度时自动获取内容。"""
    return sources.create_source(db, body)


@router.put("/sources/{source_id}/", dependencies=mutation)
def source_update(source_id: ItemId, body: SourceInput, db: Db):
    """编辑来源或关闭整个来源的前台展示。"""
    return sources.update_source(db, source_id, body)


@router.delete("/sources/{source_id}/", status_code=204, dependencies=mutation)
def source_delete(source_id: ItemId, db: Db):
    """删除自定义来源及公共目录，个人配方快照保持独立。"""
    sources.delete_source(db, source_id)
    return Response(status_code=204)


@router.post("/sources/{source_id}/sync/", dependencies=mutation)
def source_sync(source_id: ItemId, db: Db):
    """手动立即同步一个来源；有界请求在独立事务外执行。"""
    return sources.sync_source(db, source_id)
