"""独立 Worker 的领取、执行、终态结算与优雅退出入口。

上游调用在数据库锁外执行；状态转换和结算重新加锁，避免多个进程重复完成
同一任务。定时媒体清理的细节放在 generation.retention，调度仍由这里统一
采样时间。保留 generate_images 与 utc_now 作为可替换的执行及时间依赖。"""

import argparse
import logging
import signal
from datetime import timedelta
from threading import Event
from time import monotonic
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .auth_challenges import clean_expired_challenges
from .db import build_engine, build_session_factory, utc_now
from .files import (
    TYPES_BY_EXTENSION,
    asset_path,
    reference_metadata,
    reference_paths,
    write_private_file,
)
from .generation.retention import (
    ORPHAN_AFTER,
    STALE_AFTER,
    UNCERTAIN_MESSAGE,
    clean_expired_jobs,
    clean_orphan_directories,
    clean_stale_jobs,
    expired_directories,
    remove_directory,
    remove_file,
)
from .jobs import RETENTION, settle_quota
from .models import AuthAttempt, AuthSession, GeneratedAsset, Job
from .providers import ProviderError, ProviderUncertain, ReferenceImage, generate_images
from .schema import bootstrap_database
from .secrets import decrypt_key
from .settings import Settings

# 兼容旧清理入口与显式依赖注入点；实现只维护一份，避免迁移时静默改变导入契约。
__all__ = [
    "ORPHAN_AFTER",
    "STALE_AFTER",
    "UNCERTAIN_MESSAGE",
    "clean_expired_jobs",
    "clean_orphan_directories",
    "clean_stale_jobs",
    "expired_directories",
    "remove_directory",
    "remove_file",
    "claim_job",
    "mark_finished",
    "submit_to_channel",
    "process_job",
    "clean_storage",
    "process_next_job",
    "run_worker",
    "main",
    "generate_images",
    "utc_now",
]

LOGGER = logging.getLogger(__name__)


def claim_job(db: Session) -> Job | None:
    """以 SKIP LOCKED 领取最早排队任务并立即标记运行中，网络请求期间不持有领取锁。"""
    job = db.scalar(
        select(Job)
        .where(Job.status == Job.Status.QUEUED)
        .order_by(Job.created_at, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .options(selectinload(Job.user), selectinload(Job.channel))
    )
    if job is None:
        return None
    job.status = Job.Status.RUNNING
    job.started_at = utc_now()
    db.commit()
    return job


def mark_finished(
    factory: sessionmaker[Session],
    job: Job,
    status: str,
    error: str = "",
    assets=(),
) -> bool:
    """在新事务内锁定任务并写入终态。

    只允许运行中任务完成一次；确定结果按已保存张数结算，不确定结果保持
    原额度预留，防止错误释放额度后再次触发可能重复计费的请求。"""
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
    """读取当前渠道配置与任务参考图，转换为统一提供商契约；不在这里选择或重试渠道。"""
    if not job.user.is_active:
        raise ProviderError("该账号已停用，生成任务已取消。")

    channel = job.channel
    if channel is None or not channel.enabled or not channel.api_key_ciphertext:
        raise ProviderError("生图渠道已停用，请重新选择模型。")

    try:
        api_key = decrypt_key(channel.api_key_ciphertext, settings.channel_key)
        references = [
            ReferenceImage(
                data=path.read_bytes(),
                filename=path.name,
                content_type=TYPES_BY_EXTENSION[metadata["extension"]],
            )
            for path, metadata in zip(
                reference_paths(settings.media_root, job), reference_metadata(job), strict=True
            )
        ]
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
        **(
            {"references": references}
            if len(references) > 1
            else {
                "reference": references[0] if references else None,
            }
        ),
        reference_field=channel.reference_field,
    )


def process_job(factory: sessionmaker[Session], settings: Settings, job: Job) -> None:
    """执行一次已领取任务，安全保存结果并尝试终态结算。

    上游返回成功仍可能写盘失败，因此只用成功落盘的图片结算。明确失败可
    结束任务；网络或提交结果未知时标记 uncertain，禁止隐式重复调用上游。"""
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
            for position, image in enumerate(results[: job.count]):
                asset = GeneratedAsset(
                    id=uuid4(),
                    job_id=job.id,
                    position=position,
                    extension=image.extension,
                    content_type=image.content_type,
                )
                if TYPES_BY_EXTENSION.get(asset.extension) != asset.content_type:
                    raise ValueError("Unsupported output format")
                write_private_file(asset_path(settings.media_root, asset), image.data)
                assets.append(asset)
        except (OSError, ValueError):
            LOGGER.exception("Cannot store generated assets for job %s", job.id)
        if assets:
            message = (
                "部分图片未生成或保存成功，额度已按成功张数结算。"
                if len(assets) < job.count
                else ""
            )
            if mark_finished(factory, job, Job.Status.SUCCEEDED, message, assets):
                assets.clear()
        else:
            mark_finished(
                factory, job, Job.Status.UNCERTAIN, "上游返回的图片无法保存，结果待确认。"
            )
    except DBAPIError:
        # COMMIT 响应丢失时元数据可能已提交，不能误删已经属于成功任务的图片。
        assets.clear()
        raise
    finally:
        for asset in assets:
            remove_file(asset_path(settings.media_root, asset))
        for path in reference_paths(settings.media_root, job):
            remove_file(path)


def clean_storage(factory, settings) -> None:
    """统一清理任务媒体、认证限流、会话和验证码；长期素材不在范围内。"""
    now = utc_now()
    clean_stale_jobs(factory, settings.media_root, now)
    with factory.begin() as db:
        clean_expired_jobs(db, settings.media_root, now)
        clean_orphan_directories(db, settings.media_root, now)
        clean_expired_challenges(db, now)
        db.execute(delete(AuthAttempt).where(AuthAttempt.window_start < now - timedelta(days=1)))
        db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))


def process_next_job(factory, settings) -> bool:
    """领取并执行最多一个任务，返回是否领取成功，便于 CLI 单次运行和隔离测试。"""
    with factory() as db:
        job = claim_job(db)
    if job is None:
        return False
    process_job(factory, settings, job)
    return True


def run_worker(factory, settings) -> None:
    """用停止事件协调轮询、每分钟清理和退避；收到退出信号后完成当前调用再停止。"""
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
    """解析命令行参数并管理数据库引擎生命周期；执行结束始终释放连接资源。"""
    parser = argparse.ArgumentParser(
        description="Process generation jobs and expire stored images."
    )
    parser.add_argument(
        "--once", action="store_true", help="Clean storage and process at most one queued job."
    )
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
