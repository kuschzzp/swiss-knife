"""模板管理服务：数据库引用与示例文件通过提交后删除、失败补偿保持一致。"""

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.admin.schemas import TemplateInput
from app.admin.serializers import serialize_template
from app.admin.services.common import apply_fields, commit, get_record
from app.core.settings import Settings
from app.library.templates import remove_template, sync_template
from app.media.template_assets import remove_example, store_example
from app.media.template_files import remove_media
from app.persistence.models import PromptTemplate


def list_templates(db: Session):
    """按管理员指定顺序读取模板，主键保证同序号时结果稳定。"""
    templates = select(PromptTemplate).order_by(PromptTemplate.order, PromptTemplate.id)
    return [serialize_template(row) for row in db.scalars(templates)]


def create_template(body: TemplateInput, db: Session):
    """创建通过输入验证的模板，冲突时返回可读的名称占用提示。"""
    template = PromptTemplate(**body.model_dump())
    db.add(template)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "模板名称已存在。") from None
    sync_template(db, template)
    commit(db, "模板名称已存在。")
    return serialize_template(template)


def update_template(template_id: int, body: TemplateInput, db: Session):
    """锁定模板后更新元数据，保持与并发图片操作的协调。"""
    template = get_record(db, PromptTemplate, template_id, lock=True)
    apply_fields(template, body.model_dump())
    sync_template(db, template)
    commit(db, "模板名称已存在。")
    return serialize_template(template)


def upload_template_example(template_id: int, settings: Settings, db: Session, image: UploadFile):
    """先写新图片，再提交数据库引用；失败删除新文件，成功后才删除旧文件。"""
    template = get_record(db, PromptTemplate, template_id, lock=True)
    root = settings.media_root
    previous = template.example_image
    filename = store_example(image, root)
    template.example_image = filename
    try:
        sync_template(db, template)
        db.commit()
    except IntegrityError:
        db.rollback()
        remove_example(root, filename)
        raise HTTPException(409, "模板已被修改，请重新打开后上传。") from None
    remove_example(root, previous)
    return serialize_template(template)


def delete_template_example(template_id: int, settings: Settings, db: Session):
    """先提交清空图片引用，再删除原文件，避免数据库仍引用已删除图片。"""
    template = get_record(db, PromptTemplate, template_id, lock=True)
    previous = template.example_image
    template.example_image = ""
    sync_template(db, template)
    db.commit()
    remove_example(settings.media_root, previous)
    return serialize_template(template)


def delete_template(template_id: int, settings: Settings, db: Session):
    """删除模板记录成功后回收其示例文件；不会删除用户已生成的图片。"""
    template = get_record(db, PromptTemplate, template_id, lock=True)
    previous = template.example_image
    images = [*(template.result_images or []), *(template.reference_images or [])]
    remove_template(db, template.id)
    db.delete(template)
    db.commit()
    remove_example(settings.media_root, previous)
    remove_media(settings.media_root, images)
    return None
