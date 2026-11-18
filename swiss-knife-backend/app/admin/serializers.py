"""后台响应表示：显式挑选返回字段，不输出渠道密钥或加密密文。"""

from dataclasses import asdict

from app.persistence.models import Channel, ImageModel, Job, PromptTemplate, StudioPolicy
from app.providers import CAPABILITIES


def serialize_channel(channel: Channel) -> dict:
    """仅返回渠道元数据与 has_api_key 布尔值，不序列化密钥或密文。"""
    return {
        "id": channel.id,
        "name": channel.name,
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
        "example_image_url": f"/api/templates/{template.id}/example/"
        if template.example_image
        else None,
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
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_seconds": (
            max(0, (job.finished_at - job.started_at).total_seconds())
            if job.started_at and job.finished_at
            else None
        ),
        "has_reference": bool(job.reference_extension),
        "actual_count": len(images),
        "quota_exempt": job.quota_exempt,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "error": job.error,
        "images": images,
    }
