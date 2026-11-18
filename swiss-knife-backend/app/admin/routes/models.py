"""模型配置 HTTP 入口；单默认模型、渠道能力校验和批量更新由服务实现。"""

from fastapi import APIRouter, Response

from app.admin.routes.dependencies import Db, RecordId, mutation
from app.admin.schemas import ChannelModelsInput, ModelInput
from app.admin.services import models as service

router = APIRouter()


@router.put("/channels/{channel_id}/models/", dependencies=mutation)
def save_channel_models(channel_id: RecordId, body: ChannelModelsInput, db: Db):
    """接收某一渠道的完整模型选择列表并交由服务保存；返回保存后的配置，管理员身份与 CSRF 在依赖层校验。"""
    return service.save_channel_models(channel_id=channel_id, body=body, db=db)


@router.get("/models/")
def list_models(db: Db):
    """管理员读取全部模型配置；响应包含各模型能力，供后台编辑和选择默认模型。"""
    return service.list_models(db=db)


@router.post("/models/", status_code=201, dependencies=mutation)
def create_model(body: ModelInput, db: Db):
    """将验证过的单模型配置交给服务创建；渠道能力与默认模型约束由服务处理，成功返回 201。"""
    return service.create_model(body=body, db=db)


@router.put("/models/{model_id}/", dependencies=mutation)
def update_model(model_id: RecordId, body: ModelInput, db: Db):
    """按模型 ID 转发配置更新，返回更新后的模型；本层不直接修改 ORM 记录。"""
    return service.update_model(model_id=model_id, body=body, db=db)


@router.delete("/models/{model_id}/", status_code=204, dependencies=mutation)
def delete_model(model_id: RecordId, db: Db):
    """按模型 ID 请求删除；服务拒绝仍关联活动任务的配置，成功时返回 204。"""
    service.delete_model(model_id=model_id, db=db)
    return Response(status_code=204)
