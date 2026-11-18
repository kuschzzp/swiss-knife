"""在同名上游模型的多条渠道中选择一个完整满足请求的配置。

尺寸、数量、参考图、质量和背景必须由同一个渠道同时支持，不能将多个
渠道的能力并集当作某个真实渠道的能力，也不能拆成多次付费请求补齐数量。
"""

import re

from sqlalchemy.orm import Session, selectinload

from app.generation.contracts import JobInput, JobRejected
from app.generation.queries import available_models
from app.persistence.models import ImageModel
from app.providers.capabilities import model_reference_limit


def channel_order(model: ImageModel) -> tuple:
    """按优先级降序、渠道名自然序和稳定 ID 排序，避免名称中的 10 排在 2 之前。"""
    channel = model.channel
    natural_name = tuple(
        (1, int(part)) if part.isdigit() else (0, part)
        for part in re.split(r"([0-9]+)", channel.name.casefold())
    )
    return -channel.priority, natural_name, channel.id, model.id


def route_model(db: Session, submitted: JobInput) -> ImageModel:
    """逐项筛选同一上游模型的真实渠道组合，再按稳定优先级选出唯一执行渠道。"""
    requested = db.get(ImageModel, submitted.model_id)
    if requested is None:
        raise JobRejected("所选模型目前不可用。")
    candidates = list(
        db.scalars(
            available_models()
            .where(ImageModel.upstream_model == requested.upstream_model)
            .options(selectinload(ImageModel.channel))
        )
    )
    if not candidates:
        raise JobRejected("所选模型目前不可用。")
    candidates = [model for model in candidates if submitted.size in model.sizes]
    if not candidates:
        raise JobRejected("所选模型不支持这个尺寸。")
    maximum = max(model.max_images for model in candidates)
    candidates = [model for model in candidates if 1 <= submitted.count <= model.max_images]
    if not candidates:
        raise JobRejected(f"所选模型每次可生成 1 到 {maximum} 张。")
    if submitted.all_references:
        maximum = max(model_reference_limit(model) for model in candidates)
        candidates = [
            model
            for model in candidates
            if len(submitted.all_references) <= model_reference_limit(model)
        ]
        if not candidates:
            raise JobRejected(
                f"所选模型当前参数最多支持 {maximum} 张参考图。"
                if maximum
                else "所选模型不支持参考图。"
            )
    candidates = [
        model
        for model in candidates
        if submitted.quality == "auto" or submitted.quality in model.quality_options
    ]
    if not candidates:
        raise JobRejected("所选模型不支持当前质量设置。")
    candidates = [
        model
        for model in candidates
        if submitted.background == "auto" or submitted.background in model.background_options
    ]
    if not candidates:
        raise JobRejected("所选参数组合不支持当前背景设置，请调整质量、背景或尺寸。")
    return min(candidates, key=channel_order)
