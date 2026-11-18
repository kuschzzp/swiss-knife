"""创作配方接口；HTTP 层不直接提交数据库事务。"""

from uuid import UUID

from fastapi import APIRouter, Response

from app.library import recipes
from app.library.routes.dependencies import Account, Db, mutation
from app.library.schemas import RecipeInput

router = APIRouter()


@router.get("/recipes/")
def list_recipes(db: Db, user: Account):
    """读取当前登录用户的全部配方与数量上限；所有者身份由依赖注入，禁止跨用户指定。"""
    return recipes.list_recipes(db, user.id)


@router.post("/recipes/", status_code=201, dependencies=mutation)
def create_recipe(body: RecipeInput, db: Db, user: Account):
    """将提示词、设置及可选参考素材交给服务保存；该入口不发起生成，成功返回 201 和配方内容。"""
    return recipes.save_recipe(db, user.id, body)


@router.get("/recipes/{recipe_id}/")
def recipe_detail(recipe_id: UUID, db: Db, user: Account):
    """按 UUID 读取本人的配方，并返回关联素材或素材缺失状态；跨用户请求与不存在记录统一返回 404。"""
    return recipes.serialize_recipe(db, recipes.get_recipe(db, user.id, recipe_id))


@router.delete("/recipes/{recipe_id}/", status_code=204, dependencies=mutation)
def delete_recipe(recipe_id: UUID, db: Db, user: Account):
    """删除本人拥有的指定配方，成功返回 204；素材和生成记录具有独立生命周期。"""
    recipes.delete_recipe(db, user.id, recipe_id)
    return Response(status_code=204)
