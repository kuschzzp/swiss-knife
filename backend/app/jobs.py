import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, selectinload

from .db import upsert_insert, utc_now
from .files import UploadedReference, reference_path, write_private_file
from .models import Channel, DailyUsage, ImageModel, Job, StudioPolicy, User

RETENTION = timedelta(days=7)
SITE_SCOPE = "site"
BEIJING = ZoneInfo("Asia/Shanghai")


class JobRejected(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class JobInput:
    request_id: UUID
    model_id: int
    prompt: str
    size: str
    count: int
    reference: UploadedReference | None = None
    quality: str = "auto"
    background: str = "auto"

    @property
    def reference_digest(self) -> str:
        return self.reference.digest if self.reference else ""


def quota_today() -> date:
    return utc_now().astimezone(BEIJING).date()


def user_scope(user_id: int) -> str:
    return f"user:{user_id}"


def visible_jobs(user: User):
    return select(Job).where(Job.user_id == user.id, or_(Job.expires_at.is_(None), Job.expires_at > utc_now()))


def available_models():
    return select(ImageModel).join(Channel).where(
        ImageModel.enabled.is_(True), Channel.enabled.is_(True), Channel.api_key_ciphertext != ""
    )


def channel_order(model: ImageModel) -> tuple:
    channel = model.channel
    natural_name = tuple(
        (1, int(part)) if part.isdigit() else (0, part)
        for part in re.split(r"([0-9]+)", channel.name.casefold())
    )
    return -channel.priority, natural_name, channel.id, model.id


def route_model(db: Session, submitted: JobInput) -> ImageModel:
    requested = db.get(ImageModel, submitted.model_id)
    if requested is None:
        raise JobRejected("所选模型目前不可用。")
    candidates = list(db.scalars(
        available_models().where(ImageModel.upstream_model == requested.upstream_model)
        .options(selectinload(ImageModel.channel))
    ))
    if not candidates:
        raise JobRejected("所选模型目前不可用。")
    candidates = [model for model in candidates if submitted.size in model.sizes]
    if not candidates:
        raise JobRejected("所选模型不支持这个尺寸。")
    maximum = max(model.max_images for model in candidates)
    candidates = [model for model in candidates if 1 <= submitted.count <= model.max_images]
    if not candidates:
        raise JobRejected(f"所选模型每次可生成 1 到 {maximum} 张。")
    if submitted.reference:
        candidates = [model for model in candidates if model.supports_reference]
        if not candidates:
            raise JobRejected("所选模型不支持参考图。")
    candidates = [
        model for model in candidates
        if submitted.quality == "auto" or submitted.quality in model.quality_options
    ]
    if not candidates:
        raise JobRejected("所选模型不支持当前质量设置。")
    candidates = [
        model for model in candidates
        if submitted.background == "auto" or submitted.background in model.background_options
    ]
    if not candidates:
        raise JobRejected("所选参数组合不支持当前背景设置，请调整质量、背景或尺寸。")
    return min(candidates, key=channel_order)


def user_quota(db: Session, user: User) -> dict:
    if user.is_superuser:
        return {"limit": None, "remaining": None}
    limit = db.get(StudioPolicy, 1).daily_user_limit
    usage = db.scalar(select(DailyUsage).where(DailyUsage.date == quota_today(), DailyUsage.scope == user_scope(user.id)))
    remaining = max(0, limit - usage.used - usage.reserved) if usage else limit
    return {"limit": limit, "remaining": remaining}


def lock_usage(db: Session, quota_date: date, scope: str) -> DailyUsage:
    db.execute(
        upsert_insert(db, DailyUsage).values(date=quota_date, scope=scope, used=0, reserved=0)
        .on_conflict_do_nothing(index_elements=[DailyUsage.date, DailyUsage.scope])
    )
    return db.scalar(
        select(DailyUsage).where(DailyUsage.date == quota_date, DailyUsage.scope == scope).with_for_update()
    )


def reserve_quota(db: Session, user: User, quota_date: date, count: int) -> None:
    # All quota mutations lock site before user to avoid conflicting lock order.
    site = lock_usage(db, quota_date, SITE_SCOPE)
    account = lock_usage(db, quota_date, user_scope(user.id))
    policy = db.get(StudioPolicy, 1)
    if account.used + account.reserved + count > policy.daily_user_limit:
        raise JobRejected("今日个人生图额度不足。", 429)
    if site.used + site.reserved + count > policy.daily_site_limit:
        raise JobRejected("今日全站生图额度已满，请明天再试。", 429)
    site.reserved += count
    account.reserved += count


def settle_quota(db: Session, job: Job, actual_count: int) -> None:
    if job.quota_exempt:
        return
    for scope in (SITE_SCOPE, user_scope(job.user_id)):
        usage = lock_usage(db, job.quota_date, scope)
        usage.reserved -= job.count
        usage.used += actual_count


def existing_request(db: Session, user: User, submitted: JobInput) -> Job | None:
    previous = db.scalar(select(Job).where(Job.user_id == user.id, Job.request_id == submitted.request_id))
    if previous is None:
        return None

    expected = (
        submitted.model_id, submitted.prompt, submitted.size, submitted.count,
        submitted.reference_digest, submitted.quality, submitted.background,
    )
    actual = (
        previous.model_id, previous.prompt, previous.size, previous.count,
        previous.reference_digest, previous.quality, previous.background,
    )
    if previous.expires_at and previous.expires_at <= utc_now():
        raise JobRejected("这次请求的记录已过期，请重新提交。", 409)
    if expected != actual:
        raise JobRejected("请求编号已被其他生成任务使用。", 409)
    return previous


def submit_job(db: Session, user: User, submitted: JobInput, media_root: Path) -> tuple[Job, bool]:
    previous = existing_request(db, user, submitted)
    if previous:
        return previous, False

    stored_reference = None
    try:
        model = route_model(db, submitted)

        quota_date = quota_today()
        if not user.is_superuser:
            reserve_quota(db, user, quota_date, submitted.count)
        job = Job(
            id=uuid4(),
            user_id=user.id,
            channel_id=model.channel_id,
            channel_name=model.channel.name,
            request_id=submitted.request_id,
            model_id=submitted.model_id,
            model_name=model.name,
            upstream_model=model.upstream_model,
            prompt=submitted.prompt,
            size=submitted.size,
            count=submitted.count,
            quality=submitted.quality,
            background=submitted.background,
            reference_digest=submitted.reference_digest,
            reference_extension=submitted.reference.extension if submitted.reference else "",
            quota_date=quota_date,
            quota_exempt=user.is_superuser,
        )
        db.add(job)
        db.flush()
        if submitted.reference:
            stored_reference = reference_path(media_root, job)
            write_private_file(stored_reference, submitted.reference.data)
        db.commit()
    except (IntegrityError, JobRejected):
        db.rollback()
        if stored_reference:
            stored_reference.unlink(missing_ok=True)
        previous = existing_request(db, user, submitted)
        if previous:
            return previous, False
        raise
    except DBAPIError:
        # A lost response to COMMIT can hide a persisted job. Orphan cleanup handles abandoned files.
        db.rollback()
        raise
    except Exception:
        db.rollback()
        if stored_reference:
            stored_reference.unlink(missing_ok=True)
        raise
    return job, True
