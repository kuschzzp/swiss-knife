"""素材订阅版本的一次性清理：删除旧公共素材和已移除协议，不转换旧内容。"""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.generation.quota import settle_quota
from app.library.models import CreativeRecipe
from app.persistence.database import utc_now
from app.persistence.models import Channel, ImageModel, Job, PromptTemplate


def discard_previous_catalog(connection) -> None:
    """按外键顺序移除旧公共目录表，随后由新模型建表；私人素材表保持独立。"""
    connection.exec_driver_sql("DROP TABLE IF EXISTS library_favorites")
    connection.exec_driver_sql("DROP TABLE IF EXISTS library_catalog_items")


def discard_retired_content(db: Session) -> None:
    """清除旧模板和其他协议配置，结束其活动任务并释放原先预留额度。"""
    db.execute(delete(PromptTemplate))
    # 个人配方保存的文字仍独立有效，移除已不存在的旧公共目录关联即可。
    for recipe in db.scalars(select(CreativeRecipe).where(CreativeRecipe.template_id.is_not(None))):
        recipe.template_id = None
    retired_channels = select(Channel.id).where(Channel.protocol.not_in(("openai", "gemini")))
    for job in db.scalars(
        select(Job)
        .where(Job.channel_id.in_(retired_channels), Job.status.in_(("queued", "running")))
        .with_for_update()
    ):
        settle_quota(db, job, 0)
        job.status = Job.Status.FAILED
        job.error = "此渠道协议已移除，请选择 OpenAI 或 Gemini 模型重新生成。"
        job.finished_at = utc_now()
        job.expires_at = utc_now() + timedelta(days=7)
    db.flush()
    db.execute(delete(ImageModel).where(ImageModel.channel_id.in_(retired_channels)))
    db.execute(delete(Channel).where(Channel.protocol.not_in(("openai", "gemini"))))
