"""按真实协议、参考图约束与优先级选择同名上游模型渠道。

数量、尺寸、质量、背景和新增的 OpenAI 参数都属于全站画图输入，旧模型目录中的
选项不再限制用户。真实协议不能表达的参数仍明确报错，不能静默改值或拆成多次
付费请求。"""

import re

from sqlalchemy.orm import Session, selectinload

from app.generation.contracts import JobInput, JobRejected
from app.generation.queries import available_models
from app.generation.validation import model_accepts
from app.persistence.models import ImageModel
from app.providers.capabilities import validate_generation_options
from app.providers.types import ProviderError


def channel_order(model: ImageModel) -> tuple:
    """按优先级降序、渠道名自然序和稳定 ID 排序，避免名称中的 10 排在 2 之前。"""
    channel = model.channel
    natural_name = tuple(
        (1, int(part)) if part.isdigit() else (0, part)
        for part in re.split(r"([0-9]+)", channel.name.casefold())
    )
    return -channel.priority, natural_name, channel.id, model.id


def route_model(db: Session, submitted: JobInput) -> ImageModel:
    """保留用户原参数，验证公共输入后按真实协议及模型能力选路。"""
    try:
        validate_generation_options(
            size=submitted.size,
            count=submitted.count,
            quality=submitted.quality,
            background=submitted.background,
            output_format=submitted.output_format,
            output_compression=submitted.output_compression,
            complexity=submitted.complexity,
            moderation=submitted.moderation,
            input_fidelity=submitted.input_fidelity,
        )
    except ProviderError as exc:
        raise JobRejected(exc.message) from None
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
    error = None
    for model in sorted(candidates, key=channel_order):
        message = model_accepts(model, submitted)
        if not message:
            return model
        error = message
    raise JobRejected(error or "所选模型的渠道暂不支持当前画图参数。")
