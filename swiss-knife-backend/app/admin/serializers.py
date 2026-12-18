"""后台响应表示：显式挑选返回字段，不输出渠道密钥或加密密文。"""

from dataclasses import asdict

from app.media.files import reference_metadata
from app.media.template_files import cover_url
from app.persistence.models import Channel, ImageModel, Job, PromptTemplate, StudioPolicy
from app.providers import CAPABILITIES


def serialize_channel(channel: Channel) -> dict:
    """仅返回渠道元数据与 has_api_key 布尔值，不序列化密钥或密文。"""
    return {
        "id": channel.id,
        "name": channel.name,
        "display_name": channel.display_name,
        "protocol": channel.protocol,
        "base_url": channel.base_url,
        "reference_field": channel.reference_field,
        "enabled": channel.enabled,
        "priority": channel.priority,
        "has_api_key": bool(channel.api_key_ciphertext),
        "capabilities": asdict(CAPABILITIES[channel.protocol]),
    }


def serialize_model(model: ImageModel) -> dict:
    """输出模型自身能力，不将不同渠道的参数拼接为虚构组合。"""
    return {
        "id": model.id,
        "name": model.name,
        "channel_id": model.channel_id,
        "upstream_model": model.upstream_model,
        "sizes": model.sizes,
        "max_images": model.max_images,
        "enabled": model.enabled,
        "is_default": model.is_default,
        "supports_reference": model.supports_reference,
        "quality_options": model.quality_options,
        "background_options": model.background_options,
        "output_formats": model.output_formats,
        "supports_output_compression": model.supports_output_compression,
        "complexity_options": model.complexity_options,
        "moderation_options": model.moderation_options,
        "supports_input_fidelity": model.supports_input_fidelity,
        "supports_mask": model.supports_mask,
        "supports_markup": model.supports_markup,
        "supports_custom_size": model.supports_custom_size,
        "max_references": model.max_references,
    }


def serialize_template(template: PromptTemplate) -> dict:
    """将私有示例文件引用转换为带权限验证的站内 API 地址。"""
    return {
        "id": template.id,
        "name": template.name,
        "category": template.category,
        "prompt": template.prompt,
        "requires_reference": template.requires_reference,
        "enabled": template.enabled,
        "order": template.order,
        "example_image_url": cover_url(template) or None,
        "source_job_id": template.source_job_id,
        "result_count": len(template.result_images or []),
        "reference_count": len(template.reference_images or []),
    }


def serialize_policy(policy: StudioPolicy) -> dict:
    """仅输出可公开给管理页面的每日额度配置。"""
    return {
        "daily_user_limit": policy.daily_user_limit,
        "daily_site_limit": policy.daily_site_limit,
    }


def serialize_job(job: Job, username: str) -> dict:
    """构造历史任务快照与图片入口；渠道已删除时仍使用任务记录中的名称。"""
    images = []
    for image in job.images:
        url = f"/api/images/{image.id}/"
        images.append({"id": str(image.id), "url": url, "download_url": f"{url}?download=1"})
    return {
        "id": str(job.id),
        "username": username,
        "model_name": job.model_name,
        "upstream_model": job.upstream_model,
        "channel_id": job.channel_id,
        "channel_name": job.channel_name or (job.channel.name if job.channel else "历史渠道"),
        "prompt": job.prompt,
        "size": job.size,
        "count": job.count,
        "quality": job.quality,
        "background": job.background,
        "output_format": job.output_format,
        "output_compression": job.output_compression,
        "complexity": job.complexity,
        "moderation": job.moderation,
        "input_fidelity": job.input_fidelity,
        "usage": job.usage or {},
        "actual": job.actual or {},
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_seconds": (
            max(0, (job.finished_at - job.started_at).total_seconds())
            if job.started_at and job.finished_at
            else None
        ),
        "has_reference": bool(reference_metadata(job)),
        "reference_count": len(reference_metadata(job)),
        "actual_count": len(images),
        "quota_exempt": job.quota_exempt,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "error": job.error,
        "images": images,
    }
