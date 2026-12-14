"""验证所选渠道的真实协议与参考图约束，不在同名模型渠道间自动切换。

数量、尺寸、质量、背景和新增的 OpenAI 参数都属于全站画图输入，旧模型目录中的
选项不再限制用户。真实协议不能表达的参数仍明确报错，不能静默改值或拆成多次
付费请求。"""

from sqlalchemy.orm import Session, selectinload

from app.generation.contracts import JobInput, JobRejected
from app.generation.queries import available_models
from app.generation.validation import model_accepts
from app.persistence.models import ImageModel
from app.providers.capabilities import validate_generation_options
from app.providers.types import ProviderError


def route_model(db: Session, submitted: JobInput) -> ImageModel:
    """保留用户选择的渠道模型 ID，只验证该渠道的协议及能力，不自动切换同名渠道。"""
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
    requested = db.scalar(
        available_models()
        .where(ImageModel.id == submitted.model_id)
        .options(selectinload(ImageModel.channel))
    )
    if requested is None:
        raise JobRejected("所选模型目前不可用。")
    message = model_accepts(requested, submitted)
    if message:
        raise JobRejected(message)
    return requested
