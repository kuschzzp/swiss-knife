from typing import Annotated
from fastapi import APIRouter, File, Request, Response, UploadFile
from .dependencies import Db, RecordId, mutation
from ..schemas import TemplateInput
from ..services import templates as service

router = APIRouter()

@router.get("/templates/")

def list_templates(db: Db):
    return service.list_templates(db=db)

@router.post("/templates/", status_code=201, dependencies=mutation)

def create_template(body: TemplateInput, db: Db):
    return service.create_template(body=body, db=db)

@router.put("/templates/{template_id}/", dependencies=mutation)

def update_template(template_id: RecordId, body: TemplateInput, db: Db):
    return service.update_template(template_id=template_id, body=body, db=db)

@router.post("/templates/{template_id}/example/", dependencies=mutation)

def upload_template_example(template_id: RecordId, request: Request, db: Db, image: Annotated[UploadFile, File()]):
    return service.upload_template_example(template_id=template_id, settings=request.app.state.settings, db=db, image=image)

@router.delete("/templates/{template_id}/example/", dependencies=mutation)

def delete_template_example(template_id: RecordId, request: Request, db: Db):
    return service.delete_template_example(template_id=template_id, settings=request.app.state.settings, db=db)

@router.delete("/templates/{template_id}/", status_code=204, dependencies=mutation)

def delete_template(template_id: RecordId, request: Request, db: Db):
    service.delete_template(template_id=template_id, settings=request.app.state.settings, db=db)
    return Response(status_code=204)
