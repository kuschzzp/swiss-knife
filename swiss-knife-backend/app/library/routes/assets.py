"""私人素材上传、下载与删除；文件始终经本人身份校验后读取。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.library import assets
from app.library.poses import POSE_DOCUMENT_MAX_BYTES
from app.library.routes.dependencies import Account, Db, mutation
from app.library.schemas import ASSET_KIND

router = APIRouter()


@router.get("/assets/")
def list_assets(db: Db, user: Account):
    """读取当前登录用户的私人素材和存储用量；所有者 ID 取自会话，不能由请求参数指定。"""
    return assets.list_assets(db, user.id)


@router.post("/assets/", status_code=201, dependencies=mutation)
def upload_asset(
    request: Request,
    db: Db,
    user: Account,
    image: Annotated[UploadFile, File()],
    name: Annotated[str, Form(min_length=1, max_length=120)],
    kind: Annotated[ASSET_KIND, Form()] = "other",
    pose_document: Annotated[str | None, Form(max_length=POSE_DOCUMENT_MAX_BYTES)] = None,
):
    """接收图片、素材名称和分类，清理名称后交给素材服务保存；所有权来自会话，成功返回 201 及私人图片入口。"""
    name = name.strip()
    if not name or "\0" in name:
        raise HTTPException(422, "请输入有效的素材名称。")
    return assets.upload_asset(
        db, user.id, request.app.state.settings.media_root, image, name, kind, pose_document
    )


@router.patch("/assets/{asset_id}/", dependencies=mutation)
def update_asset(
    asset_id: UUID,
    request: Request,
    db: Db,
    user: Account,
    name: Annotated[str | None, Form(min_length=1, max_length=120)] = None,
    pose_document: Annotated[str | None, Form(max_length=POSE_DOCUMENT_MAX_BYTES)] = None,
    image: Annotated[UploadFile | None, File()] = None,
):
    """更新本人的素材名称、姿势文档及可选预览；所有字段都经过服务层验证。"""
    return assets.update_asset(
        db, user.id, request.app.state.settings.media_root, asset_id, name, pose_document, image
    )


@router.get("/assets/{asset_id}/image/")
def asset_image(asset_id: UUID, request: Request, db: Db, user: Account):
    """按素材 UUID 校验当前用户所有权，再返回 WebP 文件；管理员也不能越过本人校验，引用或文件缺失时返回 404。"""
    asset = assets.owned_asset(db, user.id, asset_id)
    path = assets.asset_file(
        request.app.state.settings.media_root, user.id, asset_id, asset.image_revision
    )
    if not path.is_file():
        raise HTTPException(404, "素材文件暂不可用，请重新上传。")
    return FileResponse(path, media_type="image/webp")


@router.delete("/assets/{asset_id}/", status_code=204, dependencies=mutation)
def delete_asset(asset_id: UUID, request: Request, db: Db, user: Account):
    """请求删除本人拥有的素材；数据库与文件处理交给服务，成功返回 204，关联配方会保留缺失引用提示。"""
    assets.delete_asset(db, user.id, request.app.state.settings.media_root, asset_id)
    return Response(status_code=204)
