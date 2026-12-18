"""素材浏览与收藏接口；发布可见性和幂等收藏由目录服务处理。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from app.auth.sessions import current_user
from app.library import catalog, media
from app.library.models import CatalogFavorite
from app.library.routes.dependencies import Account, Db, ItemId, mutation
from app.persistence.models import User

router = APIRouter()


@router.get("/recommendations/")
def recommendations(
    db: Db,
    user: Annotated[User | None, Depends(current_user)],
    limit: Annotated[int, Query(ge=1, le=12)] = 6,
):
    """首页只推荐系统内真实可见素材；空库返回空列表，不插入示例数据。"""
    return catalog.recommendations(db, user.id if user else None, limit)


@router.get("/items/")
def list_items(
    db: Db,
    user: Account,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str, Query(max_length=200)] = "",
    category: Annotated[str, Query(max_length=40)] = "",
    favorites: bool = False,
    source: Annotated[str, Query(max_length=120)] = "",
):
    """登录用户按关键字、分类和收藏状态浏览已发布灵感；返回分页条目和分类计数，收藏筛选仅作用于本人。"""
    return catalog.list_items(
        db, user.id, page=page, q=q, category=category, favorites=favorites, source=source
    )


@router.get("/items/{item_id}/")
def item_detail(item_id: ItemId, db: Db, user: Account):
    """读取一条已发布灵感并附加当前用户的收藏状态；不能通过猜测 ID 查看草稿。"""
    item = catalog.get_item(db, item_id)
    return catalog.serialize_item(item, db.get(CatalogFavorite, (user.id, item.id)) is not None)


@router.put("/items/{item_id}/favorite/", dependencies=mutation)
def favorite(item_id: ItemId, db: Db, user: Account):
    """为当前登录用户收藏指定条目；写入通过 CSRF 校验，重复调用仍返回已收藏状态。"""
    return catalog.favorite_item(db, user.id, item_id, True)


@router.delete("/items/{item_id}/favorite/", dependencies=mutation)
def unfavorite(item_id: ItemId, db: Db, user: Account):
    """取消当前用户对指定条目的收藏；通过服务保持重复请求幂等，不影响其他用户。"""
    return catalog.favorite_item(db, user.id, item_id, False)


@router.post("/items/{item_id}/references/{index}/", dependencies=mutation)
def add_reference(
    item_id: ItemId,
    index: Annotated[int, Path(ge=0, le=15)],
    request: Request,
    db: Db,
    user: Account,
):
    """按需返回经过校验的图片字节，前端转换为 File 后沿用正常上传流程。"""
    image = media.reference_image(db, item_id, index, request.app.state.settings.media_root)
    return Response(
        content=image.data,
        media_type=image.content_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
