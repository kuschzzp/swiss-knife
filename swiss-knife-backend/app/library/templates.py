"""管理员模板的统一素材投影；同一稳定 ID 支持详情、收藏和推荐。"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.library.models import CatalogFavorite, CatalogItem
from app.media.template_files import cover_url, image_metadata
from app.persistence.models import PromptTemplate

TEMPLATE_PREFIX = "admin-template:"


def sync_template(db: Session, template: PromptTemplate) -> CatalogItem:
    """在调用方事务内同步，启停控制可用性，管理员手动隐藏状态不会被覆盖。"""
    item_id = f"{TEMPLATE_PREFIX}{template.id}"
    with db.no_autoflush:
        item = db.get(CatalogItem, item_id)
    if item is None:
        item = CatalogItem(id=item_id, status="published")
        db.add(item)
    cover = cover_url(template)
    results = image_metadata(template.id, template.result_images or [])
    if template.example_image:
        results.insert(
            0, {"url": cover, "thumbnail_url": cover, "role": "result", "width": 0, "height": 0}
        )
    variables = list(dict.fromkeys(re.findall(r"\{\{\s*([\w.-]+)\s*\}\}", template.prompt)))
    fields = {
        "title": template.name,
        "description": "",
        "category": template.category[:40],
        "tags": [],
        "prompt": template.prompt,
        "fields": [{"key": key, "label": key, "type": "text", "default": ""} for key in variables],
        "requires_reference": template.requires_reference,
        "cover_url": cover,
        "cover_kind": "example",
        "source_name": "管理员模板",
        "source_id": str(template.id),
        "available": template.enabled,
        "images": results,
        "reference_images": image_metadata(template.id, template.reference_images or []),
        "search_text": f"{template.name} {template.category} 管理员模板",
    }
    for name, value in fields.items():
        setattr(item, name, value)
    return item


def remove_template(db: Session, template_id: int) -> None:
    """同一事务删除素材投影和收藏，不留下可访问的失效镜像。"""
    item = db.get(CatalogItem, f"{TEMPLATE_PREFIX}{template_id}")
    if item:
        for favorite in db.scalars(
            select(CatalogFavorite).where(CatalogFavorite.item_id == item.id)
        ):
            db.delete(favorite)
        db.delete(item)


def sync_existing_templates(db: Session) -> None:
    """启动迁移时补齐已有模板；不会下载图片或生成任何虚构素材。"""
    for template in db.scalars(select(PromptTemplate)):
        if db.get(CatalogItem, f"{TEMPLATE_PREFIX}{template.id}") is None:
            sync_template(db, template)


def update_template_origin(db: Session, item: CatalogItem) -> None:
    """目录内编辑管理员模板时，同事务更新原记录；避免重启或旧编辑入口覆盖新提示词。"""
    if (
        not item.id.startswith(TEMPLATE_PREFIX)
        or not item.id.removeprefix(TEMPLATE_PREFIX).isdigit()
    ):
        return
    template = db.get(PromptTemplate, int(item.id.removeprefix(TEMPLATE_PREFIX)))
    if template is None:
        return
    from fastapi import HTTPException

    if len(item.title) > 100:
        raise HTTPException(422, "管理员模板名称不能超过 100 字符。")
    template.name = item.title
    template.category = item.category
    template.prompt = item.prompt
    template.requires_reference = item.requires_reference
