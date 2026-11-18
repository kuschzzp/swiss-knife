"""管理员素材审核接口；导入始终为草稿，发布通过独立更新完成。"""

from typing import Annotated

from fastapi import APIRouter, Query

from app.library import catalog
from app.library.routes.dependencies import Account, Db, ItemId, mutation
from app.library.schemas import STATUS, CatalogUpdate, ImportInput

router = APIRouter()


@router.get("/items/")
def admin_items(
    db: Db,
    user: Account,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str, Query(max_length=200)] = "",
    category: Annotated[str, Query(max_length=40)] = "",
    status: STATUS | None = None,
):
    """管理员按关键字、分类和发布状态查询目录；可读取草稿，并返回当前管理员自己的收藏标记。"""
    return catalog.list_items(
        db, user.id, page=page, q=q, category=category, admin=True, status=status
    )


@router.get("/items/{item_id}/")
def admin_detail(item_id: ItemId, db: Db):
    """管理员按稳定条目 ID 读取完整目录记录，包括尚未发布的草稿；权限由外层管理路由统一校验。"""
    return catalog.serialize_item(catalog.get_item(db, item_id, admin=True))


@router.put("/items/{item_id}/", dependencies=mutation)
def admin_update(item_id: ItemId, body: CatalogUpdate, db: Db):
    """将局部编辑表单交给目录服务，与旧内容合并校验后保存；此入口也用于显式发布和撤回，写入需通过 CSRF。"""
    return catalog.update_item(db, item_id, body)


@router.post("/import/", dependencies=mutation)
def admin_import(body: ImportInput, db: Db):
    """接收来源标识和规范化素材批次，交给服务统一导入为待审核草稿；返回新增、更新和跳过数量。"""
    return catalog.import_items(db, body)
