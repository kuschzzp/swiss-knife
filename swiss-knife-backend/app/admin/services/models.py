"""模型管理服务：维护协议能力约束和全站单默认模型不变量。"""

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.admin.schemas import ChannelModelsInput, ModelInput
from app.admin.serializers import serialize_model
from app.admin.services.common import apply_fields, commit, get_record
from app.persistence.models import Channel, ImageModel, Job
from app.providers import ProviderError, validate_model_capabilities


def validate_for_channel(channel: Channel, model) -> None:
    """复用协议硬上限校验；将协议错误转换为后台表单可读的 422。"""
    try:
        validate_model_capabilities(
            channel.protocol,
            max_images=model.max_images,
            supports_reference=model.supports_reference,
            quality_options=model.quality_options,
            background_options=model.background_options,
            sizes=model.sizes,
        )
    except ProviderError as exc:
        raise HTTPException(422, str(exc)) from None


def lock_model_settings(db: Session) -> None:
    # 即使没有默认记录可供加行锁，也通过全局事务锁保证全站只存在一个默认模型。
    """使用事务级全局锁串行化默认模型更改；即使当前没有默认记录，也能防止并发创建两个默认项。"""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(658272614721)))


def clear_previous_default(db: Session, model_id: int | None = None) -> None:
    """在当前事务中清除其他默认标记；必须在持有模型设置锁后调用。"""
    update_defaults = update(ImageModel).where(ImageModel.is_default.is_(True))
    if model_id is not None:
        update_defaults = update_defaults.where(ImageModel.id != model_id)
    db.execute(update_defaults.values(is_default=False))


def save_channel_models(channel_id: int, body: ChannelModelsInput, db: Session):
    """整批先验证再更新；以稳定上游 ID 复用已有模型，未勾选项仅停用以保留历史关联。"""
    lock_model_settings(db)
    channel = get_record(db, Channel, channel_id, lock=True)
    for submitted in body.models:
        validate_for_channel(channel, submitted)
    existing = {
        model.upstream_model: model
        for model in db.scalars(
            select(ImageModel).where(ImageModel.channel_id == channel_id).with_for_update()
        )
    }
    if any(model.is_default for model in body.models):
        clear_previous_default(db)
    chosen = {model.upstream_model for model in body.models}
    for name, model in existing.items():
        if name not in chosen:
            model.enabled = False
            model.is_default = False
    for submitted in body.models:
        fields = submitted.model_dump()
        model = existing.get(submitted.upstream_model)
        if model is None:
            model = ImageModel(channel_id=channel_id, **fields)
            db.add(model)
        else:
            apply_fields(model, fields)
    commit(db, "模型保存失败，请重新读取渠道后重试。")
    rows = db.scalars(
        select(ImageModel)
        .where(ImageModel.channel_id == channel_id)
        .order_by(ImageModel.name, ImageModel.id)
    )
    return {"models": [serialize_model(row) for row in rows]}


def list_models(db: Session):
    """返回按默认优先、名称和主键排序的模型配置。"""
    models = select(ImageModel).order_by(
        ImageModel.is_default.desc(), ImageModel.name, ImageModel.id
    )
    return [serialize_model(row) for row in db.scalars(models)]


def create_model(body: ModelInput, db: Session):
    """持有模型设置锁并校验渠道能力后创建；默认切换与插入在同一事务完成。"""
    lock_model_settings(db)
    channel = get_record(db, Channel, body.channel_id, lock=True)
    validate_for_channel(channel, body)
    if body.is_default:
        clear_previous_default(db)
    model = ImageModel(**body.model_dump())
    db.add(model)
    commit(db, "该渠道已配置同名上游模型，或渠道已删除。")
    return serialize_model(model)


def update_model(model_id: int, body: ModelInput, db: Session):
    """协调模型设置锁和记录行锁后更新，保持全站单默认和协议能力约束。"""
    lock_model_settings(db)
    model = get_record(db, ImageModel, model_id, lock=True)
    channel = get_record(db, Channel, body.channel_id, lock=True)
    validate_for_channel(channel, body)
    if body.is_default:
        clear_previous_default(db, model_id)
    apply_fields(model, body.model_dump())
    commit(db, "该渠道已配置同名上游模型，或渠道已删除。")
    return serialize_model(model)


def delete_model(model_id: int, db: Session):
    """按任务实际选中的渠道和上游模型保护配置，避免跨渠道同名模型相互误拦截。"""
    lock_model_settings(db)
    model = get_record(db, ImageModel, model_id, lock=True)
    active_job = (
        select(Job.id)
        .where(
            Job.channel_id == model.channel_id,
            Job.upstream_model == model.upstream_model,
            Job.status.in_(("queued", "running")),
        )
        .limit(1)
    )
    if db.scalar(active_job) is not None:
        raise HTTPException(409, "该模型还有排队或生成中的任务，请等待结束后再删除。")
    db.delete(model)
    commit(db, "模型仍被其他记录使用。")
    return None
