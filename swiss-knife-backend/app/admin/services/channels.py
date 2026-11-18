"""渠道管理服务：加密保存密钥、保护地址来源变更、协调模型能力与渠道删除。"""

from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin.schemas import ChannelInput
from app.admin.serializers import serialize_channel, serialize_model
from app.admin.services.common import apply_fields, commit, get_record
from app.core.security import decrypt_key, encrypt_key
from app.core.settings import Settings
from app.persistence.models import Channel, ImageModel, Job
from app.providers import ProviderError, validate_model_capabilities
from app.providers.catalog import CatalogError, discover_catalog
from app.providers.presets import suggested_model_sizes


def write_channel_key(channel: Channel, body: ChannelInput, settings: Settings) -> None:
    """非空新密钥才覆盖原密钥；编辑时留空表示保留，初次配置则必须提供。"""
    key = body.api_key.get_secret_value() if body.api_key else ""
    if key:
        channel.api_key_ciphertext = encrypt_key(key, settings.channel_key)
    elif not channel.api_key_ciphertext:
        raise HTTPException(422, "请输入渠道 API Key。")


def list_channels(db: Session):
    """按名称和主键稳定排序渠道，并通过响应序列化移除密钥信息。"""
    return [
        serialize_channel(row)
        for row in db.scalars(select(Channel).order_by(Channel.name, Channel.id))
    ]


def create_channel(body: ChannelInput, settings: Settings, db: Session):
    """校验并加密渠道密钥后创建记录；名称冲突由统一提交逻辑转换。"""
    channel = Channel(**body.model_dump(exclude={"api_key"}))
    write_channel_key(channel, body, settings)
    db.add(channel)
    commit(db, "渠道名称已存在。")
    return serialize_channel(channel)


def update_channel(channel_id: int, body: ChannelInput, settings: Settings, db: Session):
    """锁定渠道后更新；协议或服务来源改变时要求重新输入密钥，防止旧密钥被发送到新来源。"""
    channel = get_record(db, Channel, channel_id, lock=True)
    previous, target = urlsplit(channel.base_url), urlsplit(body.base_url)

    def origin(url):
        return (
            url.scheme.lower(),
            url.hostname,
            url.port or (443 if url.scheme == "https" else 80),
        )

    changed = channel.protocol != body.protocol or origin(previous) != origin(target)
    if changed and not (body.api_key and body.api_key.get_secret_value()):
        raise HTTPException(422, "更换渠道协议或服务地址来源时，请重新输入 API Key。")
    if channel.protocol != body.protocol:
        for model in db.scalars(
            select(ImageModel).where(
                ImageModel.channel_id == channel_id, ImageModel.enabled.is_(True)
            )
        ):
            try:
                validate_model_capabilities(
                    body.protocol,
                    max_images=model.max_images,
                    supports_reference=model.supports_reference,
                    quality_options=model.quality_options,
                    background_options=model.background_options,
                    sizes=model.sizes,
                )
            except ProviderError as exc:
                raise HTTPException(
                    422, "已有模型能力不兼容，请先调整或停用模型。" + str(exc)
                ) from None
    apply_fields(channel, body.model_dump(exclude={"api_key"}))
    write_channel_key(channel, body, settings)
    commit(db, "渠道名称已存在。")
    return serialize_channel(channel)


def delete_channel(channel_id: int, db: Session):
    """锁定渠道并检查模型与活动任务引用，避免删除待执行任务所需的渠道。"""
    channel = get_record(db, Channel, channel_id, lock=True)
    if (
        db.scalar(select(ImageModel.id).where(ImageModel.channel_id == channel_id).limit(1))
        is not None
    ):
        raise HTTPException(409, "请先移除该渠道的模型。")
    active_job = (
        select(Job.id)
        .where(Job.channel_id == channel_id, Job.status.in_(("queued", "running")))
        .limit(1)
    )
    if db.scalar(active_job) is not None:
        raise HTTPException(409, "该渠道还有待处理任务。")
    db.delete(channel)
    commit(db, "渠道仍被其他记录使用。")
    return None


def discover_channel(channel_id: int, settings: Settings, db: Session):
    """解密密钥并读取目录，仅合并展示已有配置与发现项，不自动保存或启用模型。"""
    channel = get_record(db, Channel, channel_id)
    try:
        key = decrypt_key(channel.api_key_ciphertext, settings.channel_key)
        catalog = discover_catalog(channel.base_url, key, channel.protocol)
        advertised = catalog["models"]
    except ValueError as exc:
        raise HTTPException(400, "无法读取渠道密钥，请重新保存 API Key。") from exc
    except CatalogError as exc:
        raise HTTPException(502, str(exc)) from exc

    configured = {
        model.upstream_model: model
        for model in db.scalars(select(ImageModel).where(ImageModel.channel_id == channel_id))
    }
    rows = []
    advertised_ids = {row["upstream_model"] for row in advertised}
    for row in advertised:
        model = configured.get(row["upstream_model"])
        fields = (
            serialize_model(model)
            if model
            else {
                "name": row["upstream_model"][:100],
                "upstream_model": row["upstream_model"],
                "sizes": suggested_model_sizes(channel.protocol, row["upstream_model"]),
                "max_images": 1,
                "supports_reference": suggested_model_sizes(channel.protocol, row["upstream_model"])
                != ["1024x1024"],
                "quality_options": [],
                "background_options": [],
                "enabled": False,
                "is_default": False,
            }
        )
        rows.append(
            {
                **fields,
                "configured": model is not None,
                "missing": False,
                "image_candidate": row["image_candidate"],
            }
        )
    for model_id, model in configured.items():
        if model_id not in advertised_ids:
            rows.append(
                {
                    **serialize_model(model),
                    "configured": True,
                    "missing": True,
                    "image_candidate": True,
                }
            )
    rows.sort(
        key=lambda row: (
            not row["enabled"],
            not row["image_candidate"],
            row["upstream_model"].casefold(),
        )
    )
    return {"models": rows, "source": catalog["source"], "notice": catalog["notice"]}
