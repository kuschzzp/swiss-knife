"""Templates administration use cases."""
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ...models import PromptTemplate
from ...settings import Settings
from ...template_assets import remove_example, store_example
from ..schemas import TemplateInput
from ..serializers import serialize_template
from .common import get_record, apply_fields, commit


def list_templates(db: Session):
    templates = select(PromptTemplate).order_by(PromptTemplate.order, PromptTemplate.id)
    return [serialize_template(row) for row in db.scalars(templates)]


def create_template(body: TemplateInput, db: Session):
    template = PromptTemplate(**body.model_dump())
    db.add(template)
    commit(db, "模板名称已存在。")
    return serialize_template(template)


def update_template(template_id: int, body: TemplateInput, db: Session):
    template = get_record(db, PromptTemplate, template_id, lock=True)
    apply_fields(template, body.model_dump())
    commit(db, "模板名称已存在。")
    return serialize_template(template)


def upload_template_example(template_id: int, settings: Settings, db: Session, image: UploadFile):
    template = get_record(db, PromptTemplate, template_id, lock=True)
    root = settings.media_root
    previous = template.example_image
    filename = store_example(image, root)
    template.example_image = filename
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        remove_example(root, filename)
        raise HTTPException(409, "模板已被修改，请重新打开后上传。") from None
    remove_example(root, previous)
    return serialize_template(template)


def delete_template_example(template_id: int, settings: Settings, db: Session):
    template = get_record(db, PromptTemplate, template_id, lock=True)
    previous = template.example_image
    template.example_image = ""
    db.commit()
    remove_example(settings.media_root, previous)
    return serialize_template(template)


def delete_template(template_id: int, settings: Settings, db: Session):
    template = get_record(db, PromptTemplate, template_id, lock=True)
    previous = template.example_image
    db.delete(template)
    db.commit()
    remove_example(settings.media_root, previous)
    return None
