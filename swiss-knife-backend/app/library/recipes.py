"""私人配方应用服务：保存可复用的提示词、设置和关联素材，不触发生成。"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.library.assets import lock_owner, owned_asset, serialize_asset
from app.library.models import CreativeRecipe, PersonalAsset
from app.library.schemas import RecipeInput

MAX_RECIPES = 200


def serialize_recipe(db: Session, recipe: CreativeRecipe) -> dict:
    """仅解析本人仍存在的关联素材；保留原素材 ID 以明确区分从未引用和引用已删除。"""
    ids = recipe.reference_asset_ids or (
        [str(recipe.reference_asset_id)] if recipe.reference_asset_id else []
    )
    rows = (
        list(
            db.scalars(
                select(PersonalAsset).where(
                    PersonalAsset.id.in_([UUID(value) for value in ids]),
                    PersonalAsset.user_id == recipe.user_id,
                )
            )
        )
        if ids
        else []
    )
    by_id = {str(row.id): row for row in rows}
    references = [serialize_asset(by_id[value]) if value in by_id else None for value in ids]
    required = max(recipe.required_reference_count or 0, len(ids), int(recipe.requires_reference))
    missing_count = required - sum(item is not None for item in references)
    return {
        "id": str(recipe.id),
        "name": recipe.name,
        "prompt": recipe.prompt,
        "options": recipe.options,
        "reference_asset_id": ids[0] if ids else None,
        "reference_asset": references[0] if references else None,
        # 旧布尔字段只表示已关联素材失效；未保存图像的配方通过数量字段要求重新补图。
        "reference_missing": any(item is None for item in references),
        "reference_asset_ids": ids,
        "reference_assets": references,
        "reference_descriptions": recipe.reference_descriptions or [""] * required,
        "required_reference_count": required,
        "reference_missing_count": missing_count,
        "requires_reference": recipe.requires_reference,
        "template_id": recipe.template_id,
        "values": recipe.values,
        "created_at": recipe.created_at.isoformat(),
    }


def list_recipes(db: Session, user_id: int) -> dict:
    """按创建时间与主键返回本人的配方，同时声明数量上限。"""
    recipes = list(
        db.scalars(
            select(CreativeRecipe)
            .where(CreativeRecipe.user_id == user_id)
            .order_by(
                CreativeRecipe.created_at.desc(),
                CreativeRecipe.id,
            )
        )
    )
    return {
        "items": [serialize_recipe(db, row) for row in recipes],
        "total": len(recipes),
        "max_count": MAX_RECIPES,
    }


def get_recipe(db: Session, user_id: int, recipe_id: UUID) -> CreativeRecipe:
    """通过 UUID 与所有者共同读取配方；不存在或不属于本人时统一返回 404。"""
    recipe = db.scalar(
        select(CreativeRecipe).where(
            CreativeRecipe.id == recipe_id, CreativeRecipe.user_id == user_id
        )
    )
    if recipe is None:
        raise HTTPException(404, "创作配方不存在或已删除。")
    return recipe


def save_recipe(db: Session, user_id: int, body: RecipeInput) -> dict:
    """在所有者锁内检查配方上限和参考素材归属，保存设置快照，不自动生成或上传文件。"""
    lock_owner(db, user_id)
    if (
        db.scalar(
            select(func.count())
            .select_from(CreativeRecipe)
            .where(CreativeRecipe.user_id == user_id)
        )
        >= MAX_RECIPES
    ):
        raise HTTPException(409, "最多保存200份配方，请先删除不再需要的配方。")
    ids = (
        body.reference_asset_ids
        if body.reference_asset_ids is not None
        else ([body.reference_asset_id] if body.reference_asset_id else [])
    )
    for asset_id in ids:
        owned_asset(db, user_id, asset_id)
    fields = body.model_dump()
    fields["reference_asset_ids"] = [str(value) for value in ids]
    fields["reference_asset_id"] = ids[0] if ids else None
    required = body.required_reference_count
    required = required if required is not None else max(len(ids), int(body.requires_reference))
    fields["required_reference_count"] = required
    fields["reference_descriptions"] = body.reference_descriptions or [""] * required
    if required:
        fields["requires_reference"] = True
    recipe = CreativeRecipe(user_id=user_id, **fields)
    db.add(recipe)
    db.commit()
    return serialize_recipe(db, recipe)


def delete_recipe(db: Session, user_id: int, recipe_id: UUID) -> None:
    """只删除本人的配方；关联素材和已生成任务均独立保留。"""
    recipe = get_recipe(db, user_id, recipe_id)
    db.delete(recipe)
    db.commit()
