"""渠道管理服务：加密保存密钥、保护地址来源变更、协调模型能力与渠道删除。"""

from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.admin.schemas import ChannelDiscoveryInput, ChannelInput
from app.admin.serializers import serialize_channel, serialize_model
from app.admin.services.common import apply_fields, commit, get_record
from app.admin.services.models import lock_model_settings
from app.core.logging import log_context
from app.core.security import decrypt_key, encrypt_key
from app.core.settings import Settings
from app.persistence.models import Channel, ImageModel, Job
from app.providers import ProviderError, validate_model_capabilities
from app.providers.catalog import CatalogError, discover_catalog
from app.providers.protocols import suggested_model_sizes


def connection_changed(channel: Channel, protocol: str, base_url: str) -> bool:
    """仅比较协议和标准化来源，路径调整允许沿用同一服务的密钥。"""

    def origin(value: str):
        url = urlsplit(value)
        return (
            url.scheme.lower(),
            url.hostname,
            url.port or (443 if url.scheme == "https" else 80),
        )

    return channel.protocol != protocol or origin(channel.base_url) != origin(base_url)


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
    changed = connection_changed(channel, body.protocol, body.base_url)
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
                    output_formats=model.output_formats,
                    supports_output_compression=model.supports_output_compression,
                    complexity_options=model.complexity_options,
                    moderation_options=model.moderation_options,
                    supports_input_fidelity=model.supports_input_fidelity,
                    supports_mask=model.supports_mask,
                    supports_markup=model.supports_markup,
                    supports_custom_size=model.supports_custom_size,
                    max_references=model.max_references,
                    upstream_model=model.upstream_model,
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
    """删除渠道及其本地模型配置；活动任务受保护，历史任务快照和图片继续保留。

    与模型增删共用全局锁并按相同顺序锁渠道，避免默认模型更新或批量保存
    在删除过程中重新插入配置。历史 Job 的渠道外键由数据库置空，不级联删除。
    """
    lock_model_settings(db)
    channel = get_record(db, Channel, channel_id, lock=True)
    active_job = (
        select(Job.id)
        .where(
            Job.channel_id == channel_id,
            Job.status.in_(("queued", "running")),
            Job.deleted_at.is_(None),
        )
        .limit(1)
    )
    if db.scalar(active_job) is not None:
        raise HTTPException(409, "该渠道还有排队或生成中的任务，请等待结束后再删除。")
    # 渠道密钥随渠道记录一并删除；仅清理本地配置，不修改上游目录或已生成文件。
    db.execute(delete(ImageModel).where(ImageModel.channel_id == channel_id))
    db.delete(channel)
    commit(db, "渠道仍被其他记录使用。")
    return None


def discover_channel(channel_id: int, settings: Settings, db: Session):
    """已保存渠道复用草稿预览用例，保持权限与密钥校验规则一致。"""
    channel = get_record(db, Channel, channel_id)
    return discover_channel_draft(
        ChannelDiscoveryInput(
            channel_id=channel.id, protocol=channel.protocol, base_url=channel.base_url
        ),
        settings,
        db,
    )


def discover_channel_draft(body: ChannelDiscoveryInput, settings: Settings, db: Session):
    """读取草稿目录但不落库；复用旧密钥前核对来源，避免凭据发往其他服务。"""
    channel = get_record(db, Channel, body.channel_id) if body.channel_id else None
    key = body.api_key.get_secret_value() if body.api_key else ""
    if not key:
        if channel is None:
            raise HTTPException(422, "请输入渠道 API Key。")
        if connection_changed(channel, body.protocol, body.base_url):
            raise HTTPException(422, "更换渠道协议或服务地址来源时，请重新输入 API Key。")
        try:
            key = decrypt_key(channel.api_key_ciphertext, settings.channel_key)
        except ValueError as exc:
            raise HTTPException(400, "无法读取渠道密钥，请重新保存 API Key。") from exc
    try:
        # 模型发现日志与当前渠道和HTTP请求关联，不把渠道地址或密钥放入上下文。
        with log_context(channel_id=body.channel_id):
            catalog = discover_catalog(body.base_url, key, body.protocol)
        advertised = catalog["models"]
    except CatalogError as exc:
        raise HTTPException(502, str(exc)) from exc

    configured = {
        model.upstream_model: model
        for model in db.scalars(select(ImageModel).where(ImageModel.channel_id == body.channel_id))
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
                "sizes": suggested_model_sizes(body.protocol, row["upstream_model"]),
                "max_images": 1,
                "supports_reference": suggested_model_sizes(body.protocol, row["upstream_model"])
                != ["1024x1024"],
                "quality_options": [],
                "background_options": [],
                "output_formats": ["png"],
                "supports_output_compression": False,
                "complexity_options": [],
                "moderation_options": [],
                "supports_input_fidelity": False,
                "supports_mask": False,
                "supports_markup": False,
                "supports_custom_size": suggested_model_sizes(body.protocol, row["upstream_model"])
                != ["1024x1024"],
                "max_references": 0,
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
