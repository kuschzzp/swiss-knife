"""渠道配置与目录发现的 HTTP 入口；密钥和事务规则交由渠道服务。"""

from fastapi import APIRouter, Request, Response

from app.admin.routes.dependencies import Db, RecordId, mutation
from app.admin.schemas import ChannelDiscoveryInput, ChannelInput
from app.admin.services import channels as service

router = APIRouter()


@router.get("/channels/")
def list_channels(db: Db):
    """管理员读取全部渠道配置；仅转发到渠道服务，响应不会包含密钥明文或密文。"""
    return service.list_channels(db=db)


@router.post("/channels/", status_code=201, dependencies=mutation)
def create_channel(body: ChannelInput, request: Request, db: Db):
    """接收已验证的渠道表单，并将运行时加密配置交给服务创建记录；成功返回 201。管理员身份与 CSRF 由路由依赖校验。"""
    return service.create_channel(body=body, settings=request.app.state.settings, db=db)


@router.put("/channels/{channel_id}/", dependencies=mutation)
def update_channel(channel_id: RecordId, body: ChannelInput, request: Request, db: Db):
    """依据路径中的渠道 ID 更新配置；本层只传递已验证表单和运行配置，密钥保留或替换规则由服务处理。"""
    return service.update_channel(
        channel_id=channel_id, body=body, settings=request.app.state.settings, db=db
    )


@router.post("/channels/discover/", dependencies=mutation)
def discover_channel_draft(body: ChannelDiscoveryInput, request: Request, db: Db):
    """预览未保存渠道的模型目录；操作不创建渠道或模型配置。"""
    return service.discover_channel_draft(body=body, settings=request.app.state.settings, db=db)


@router.delete("/channels/{channel_id}/", status_code=204, dependencies=mutation)
def delete_channel(channel_id: RecordId, db: Db):
    """管理员删除指定渠道；引用检查和事务由服务执行，成功返回无响应体的 204。"""
    service.delete_channel(channel_id=channel_id, db=db)
    return Response(status_code=204)


@router.post("/channels/{channel_id}/discover/", dependencies=mutation)
def discover_channel(channel_id: RecordId, request: Request, db: Db):
    """使用已保存渠道配置发现模型目录，返回发现项与已有配置的合并结果；该入口不保存或启用模型。"""
    return service.discover_channel(
        channel_id=channel_id, settings=request.app.state.settings, db=db
    )
