import argparse
import logging
import shutil
import signal
from datetime import timedelta
from itertools import batched
from threading import Event
from time import monotonic
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .db import build_engine, build_session_factory, utc_now
from .files import TYPES_BY_EXTENSION, asset_path, job_directory, reference_path, write_private_file
from .jobs import RETENTION, settle_quota
from .models import AuthAttempt, AuthSession, GeneratedAsset, Job
from .providers import ProviderError, ProviderUncertain, ReferenceImage, generate_images
from .schema import bootstrap_database
from .secrets import decrypt_key
from .settings import Settings

LOGGER = logging.getLogger(__name__)
STALE_AFTER = timedelta(minutes=10)
ORPHAN_AFTER = timedelta(hours=1)
UNCERTAIN_MESSAGE = "生成结果暂无法确认。为避免重复计费，系统不会自动重试。"


def claim_job(db: Session) -> Job | None:
    job = db.scalar(
        select(Job).where(Job.status == Job.Status.QUEUED)
        .order_by(Job.created_at, Job.id).limit(1).with_for_update(skip_locked=True)
        .options(selectinload(Job.user), selectinload(Job.channel))
    )
    if job is None:
        return None
    job.status = Job.Status.RUNNING
    job.started_at = utc_now()
    db.commit()
    return job


def mark_finished(
    factory: sessionmaker[Session], job: Job, status: str, error: str = "", assets=(),
) -> bool:
    with factory.begin() as db:
        current = db.scalar(select(Job).where(Job.id == job.id).with_for_update())
        if current is None or current.status != Job.Status.RUNNING:
            return False
        if status != Job.Status.UNCERTAIN:
            settle_quota(db, current, len(assets))
        db.add_all(assets)
        now = utc_now()
        current.status = status
        current.error = error[:500]
        current.finished_at = now
        current.expires_at = now + RETENTION
    return True


def submit_to_channel(job: Job, settings: Settings):
    if not job.user.is_active:
        raise ProviderError("该账号已停用，生成任务已取消。")

    channel = job.channel
    if channel is None or not channel.enabled or not channel.api_key_ciphertext:
        raise ProviderError("生图渠道已停用，请重新选择模型。")

    try:
        api_key = decrypt_key(channel.api_key_ciphertext, settings.channel_key)
        reference = None
        if job.reference_extension:
            reference = ReferenceImage(
                data=reference_path(settings.media_root, job).read_bytes(),
                filename=f"reference.{job.reference_extension}",
                content_type=TYPES_BY_EXTENSION[job.reference_extension],
            )
    except (ValueError, OSError, KeyError) as exc:
        raise ProviderError("无法读取参考图或渠道配置，请检查后重试。") from exc

    return generate_images(
        channel.protocol,
        base_url=channel.base_url,
        api_key=api_key,
        model=job.upstream_model,
        prompt=job.prompt,
        size=job.size,
        count=job.count,
        quality=job.quality,
        background=job.background,
        reference=reference,
        reference_field=channel.reference_field,
    )


def process_job(factory: sessionmaker[Session], settings: Settings, job: Job) -> None:
    assets = []
    try:
        try:
            results = submit_to_channel(job, settings)
        except ProviderUncertain as exc:
            mark_finished(factory, job, Job.Status.UNCERTAIN, exc.message)
            return
        except ProviderError as exc:
            mark_finished(factory, job, Job.Status.FAILED, exc.message)
            return
        except Exception:
            LOGGER.exception("Unexpected provider error on job %s", job.id)
            mark_finished(factory, job, Job.Status.UNCERTAIN, UNCERTAIN_MESSAGE)
            return

        try:
            for position, image in enumerate(results[:job.count]):
                asset = GeneratedAsset(
                    id=uuid4(), job_id=job.id, position=position,
                    extension=image.extension, content_type=image.content_type,
                )
                if TYPES_BY_EXTENSION.get(asset.extension) != asset.content_type:
                    raise ValueError("Unsupported output format")
                write_private_file(asset_path(settings.media_root, asset), image.data)
                assets.append(asset)
        except (OSError, ValueError):
            LOGGER.exception("Cannot store generated assets for job %s", job.id)
        if assets:
            message = "部分图片未生成或保存成功，额度已按成功张数结算。" if len(assets) < job.count else ""
            if mark_finished(factory, job, Job.Status.SUCCEEDED, message, assets):
                assets.clear()
        else:
            mark_finished(factory, job, Job.Status.UNCERTAIN, "上游返回的图片无法保存，结果待确认。")
    except DBAPIError:
        # A lost COMMIT response might hide successful metadata writes.
        assets.clear()
        raise
    finally:
        for asset in assets:
            remove_file(asset_path(settings.media_root, asset))
        if job.reference_extension:
            remove_file(reference_path(settings.media_root, job))


def remove_file(path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        LOGGER.exception("Unable to remove private image %s", path)


def clean_stale_jobs(factory, media_root, now):
    with factory.begin() as db:
        jobs = list(db.scalars(
            select(Job).where(Job.status == Job.Status.RUNNING, Job.started_at < now - STALE_AFTER)
            .limit(100).with_for_update(skip_locked=True)
        ))
        for job in jobs:
            job.status = Job.Status.UNCERTAIN
            job.error = UNCERTAIN_MESSAGE
            job.finished_at = now
            job.expires_at = now + RETENTION

    for job in jobs:
        if job.reference_extension:
            remove_file(reference_path(media_root, job))


def remove_directory(path):
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return True
    except OSError:
        LOGGER.exception("Unable to remove private job directory %s", path)
        return False
    return True


def clean_expired_jobs(db, media_root, now):
    expired = list(db.scalars(select(Job.id).where(Job.expires_at <= now).limit(500)))
    removed = [job_id for job_id in expired if remove_directory(job_directory(media_root, job_id))]
    if removed:
        db.execute(delete(Job).where(Job.id.in_(removed), Job.expires_at <= now))


def expired_directories(root, cutoff):
    for path in root.iterdir():
        try:
            job_id = UUID(path.name)
            if path.name != str(job_id) or path.is_symlink() or not path.is_dir():
                continue
            if path.stat().st_mtime >= cutoff:
                continue
        except (FileNotFoundError, ValueError):
            continue
        yield job_id, path


def clean_orphan_directories(db, media_root, now):
    root = media_root / "jobs"
    if not root.is_dir():
        return
    cutoff = (now - ORPHAN_AFTER).timestamp()
    for group in batched(expired_directories(root, cutoff), 250):
        existing = set(db.scalars(select(Job.id).where(Job.id.in_([job_id for job_id, _ in group]))))
        for job_id, path in group:
            if job_id not in existing:
                remove_directory(path)


def clean_storage(factory, settings) -> None:
    now = utc_now()
    clean_stale_jobs(factory, settings.media_root, now)
    with factory.begin() as db:
        clean_expired_jobs(db, settings.media_root, now)
        clean_orphan_directories(db, settings.media_root, now)
        db.execute(delete(AuthAttempt).where(AuthAttempt.window_start < now - timedelta(days=1)))
        db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))


def process_next_job(factory, settings) -> bool:
    with factory() as db:
        job = claim_job(db)
    if job is None:
        return False
    process_job(factory, settings, job)
    return True


def run_worker(factory, settings) -> None:
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    next_cleanup = 0.0
    while not stop.is_set():
        try:
            if monotonic() >= next_cleanup:
                clean_storage(factory, settings)
                next_cleanup = monotonic() + 60
            if not process_next_job(factory, settings):
                stop.wait(1)
        except (DBAPIError, OSError):
            LOGGER.exception("Worker could not finish its current iteration")
            stop.wait(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Process generation jobs and expire stored images.")
    parser.add_argument("--once", action="store_true", help="Clean storage and process at most one queued job.")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    settings.validate_runtime()
    engine = build_engine(settings.database_url)
    try:
        bootstrap_database(engine, settings)
        factory = build_session_factory(engine)
        if options.once:
            clean_storage(factory, settings)
            process_next_job(factory, settings)
        else:
            run_worker(factory, settings)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
