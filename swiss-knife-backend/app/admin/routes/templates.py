"""模板与示例图片的 HTTP 入口；不在路由中实现私有文件生命周期。"""

from typing import Annotated

from fastapi import APIRouter, File, Request, Response, UploadFile

from app.admin.routes.dependencies import Db, RecordId, mutation
from app.admin.schemas import TemplateInput
from app.admin.services import templates as service

router = APIRouter()


@router.get("/templates/")
def list_templates(db: Db):
    """管理员读取传统提示词模板列表；排序与示例图片地址由服务统一生成。"""
    return service.list_templates(db=db)


@router.post("/templates/", status_code=201, dependencies=mutation)
def create_template(body: TemplateInput, db: Db):
    """接收模板元数据并创建传统模板；图片通过独立上传接口维护，成功返回 201。"""
    return service.create_template(body=body, db=db)


@router.put("/templates/{template_id}/", dependencies=mutation)
def update_template(template_id: RecordId, body: TemplateInput, db: Db):
    """根据路径中的模板 ID 更新元数据；返回服务序列化后的模板，写入需通过管理员与 CSRF 校验。"""
    return service.update_template(template_id=template_id, body=body, db=db)


@router.post("/templates/{template_id}/example/", dependencies=mutation)
def upload_template_example(
    template_id: RecordId, request: Request, db: Db, image: Annotated[UploadFile, File()]
):
    """接收 multipart 示例图片，将模板 ID、上传对象和媒体配置交给服务；返回更新后的模板及其示例入口。"""
    return service.upload_template_example(
        template_id=template_id, settings=request.app.state.settings, db=db, image=image
    )


@router.delete("/templates/{template_id}/example/", dependencies=mutation)
def delete_template_example(template_id: RecordId, request: Request, db: Db):
    """管理员移除指定模板的示例图片；文件回收由服务协调，响应保留模板本身。"""
    return service.delete_template_example(
        template_id=template_id, settings=request.app.state.settings, db=db
    )


@router.delete("/templates/{template_id}/", status_code=204, dependencies=mutation)
def delete_template(template_id: RecordId, request: Request, db: Db):
    """删除指定模板及其示例文件引用；事务和文件回收由服务处理，成功返回 204。"""
    service.delete_template(template_id=template_id, settings=request.app.state.settings, db=db)
    return Response(status_code=204)
