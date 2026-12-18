"""生成记录和可用模型的公共查询边界。

这里只构造 SQLAlchemy 查询，调用方决定加载关系、分页以及事务生命周期。
"""

from sqlalchemy import or_, select

from app.persistence.database import utc_now
from app.persistence.models import Channel, ImageModel, Job, User


def visible_jobs(user: User):
    """构造当前用户尚未删除且未过期的记录查询；排队和运行中任务尚未开始保留期倒计时。"""
    return select(Job).where(
        Job.user_id == user.id,
        Job.deleted_at.is_(None),
        or_(Job.expires_at.is_(None), Job.expires_at > utc_now()),
    )


def available_models():
    """只选择模型启用、渠道启用且已配置 Key 的记录，供目录展示和任务选路共用。"""
    return (
        select(ImageModel)
        .join(Channel)
        .where(
            ImageModel.enabled.is_(True),
            Channel.enabled.is_(True),
            Channel.api_key_ciphertext != "",
        )
    )
