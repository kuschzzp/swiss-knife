"""Models administration use cases."""
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from ...models import Channel, ImageModel, Job
from ...providers import ProviderError, validate_model_capabilities
from ..schemas import ModelInput, ChannelModelsInput
from ..serializers import serialize_model
from .common import get_record, apply_fields, commit



def validate_for_channel(channel: Channel, model) -> None:
    try:
        validate_model_capabilities(channel.protocol, max_images=model.max_images,
            supports_reference=model.supports_reference, quality_options=model.quality_options,
            background_options=model.background_options, sizes=model.sizes)
    except ProviderError as exc:
        raise HTTPException(422, str(exc)) from None


def lock_model_settings(db: Session) -> None:
    # Serialize changes to the single-default invariant, including when no default exists.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(658272614721)))


def clear_previous_default(db: Session, model_id: int | None = None) -> None:
    update_defaults = update(ImageModel).where(ImageModel.is_default.is_(True))
    if model_id is not None:
        update_defaults = update_defaults.where(ImageModel.id != model_id)
    db.execute(update_defaults.values(is_default=False))


def save_channel_models(channel_id: int, body: ChannelModelsInput, db: Session):
    lock_model_settings(db)
    channel = get_record(db, Channel, channel_id, lock=True)
    for submitted in body.models:
        validate_for_channel(channel, submitted)
    existing = {model.upstream_model: model for model in db.scalars(
        select(ImageModel).where(ImageModel.channel_id == channel_id).with_for_update()
    )}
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
        select(ImageModel).where(ImageModel.channel_id == channel_id).order_by(ImageModel.name, ImageModel.id)
    )
    return {"models": [serialize_model(row) for row in rows]}


def list_models(db: Session):
    models = select(ImageModel).order_by(ImageModel.is_default.desc(), ImageModel.name, ImageModel.id)
    return [serialize_model(row) for row in db.scalars(models)]


def create_model(body: ModelInput, db: Session):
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
    lock_model_settings(db)
    model = get_record(db, ImageModel, model_id, lock=True)
    active_job = select(Job.id).where(Job.model_id == model_id, Job.status.in_(("queued", "running"))).limit(1)
    if db.scalar(active_job) is not None:
        raise HTTPException(409, "该模型还有待处理任务。")
    db.delete(model)
    commit(db, "模型仍被其他记录使用。")
    return None
