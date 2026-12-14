"""生成任务执行服务：领取、执行、终态结算、媒体清理与轮询。

上游调用在数据库锁外执行；状态转换和结算重新加锁，避免多个进程重复完成
同一任务。定时媒体清理的细节放在 generation.retention，调度仍由这里统一
采样时间。保留 generate_images 与 utc_now 作为可替换的执行及时间依赖。"""

import logging
import signal
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import timedelta
from threading import Event
from time import monotonic
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.auth.challenges import clean_expired_challenges
from app.core.logging import log_context, log_event
from app.core.security import decrypt_key, safety_identifier
from app.core.settings import Settings
from app.generation.constants import RETENTION
from app.generation.quota import settle_quota
from app.generation.retention import (
    FAILED_MESSAGE,
    clean_expired_jobs,
    clean_orphan_directories,
    clean_stale_jobs,
    remove_file,
)
from app.media.files import (
    TYPES_BY_EXTENSION,
    asset_path,
    markup_path,
    mask_path,
    reference_metadata,
    reference_paths,
    write_private_file,
)
from app.persistence.database import utc_now
from app.persistence.models import AuthAttempt, AuthSession, GeneratedAsset, Job, User
from app.providers import ProviderError, ProviderUncertain, ReferenceImage, generate_images

LOGGER = logging.getLogger(__name__)


def claim_job(db: Session) -> Job | None:
    """在短事务内领取最早的可用任务并标记运行中。

    PostgreSQL 用 SKIP LOCKED 跳过已加锁的行，SQLite 由引擎的 BEGIN IMMEDIATE 串行化写事务。
    """
    job = db.scalar(
        select(Job)
        .where(Job.status == Job.Status.QUEUED, Job.deleted_at.is_(None))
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
    log_event(
        LOGGER,
        logging.INFO,
        "job.claimed",
        "Worker已领取生成任务",
        job_id=str(job.id),
        channel_id=str(job.channel_id),
        model=job.upstream_model,
        user_id=str(job.user_id),
        requested_count=job.count,
    )
    return job


def mark_finished(
    factory: sessionmaker[Session],
    job: Job,
    status: str,
    error: str = "",
    assets=(),
    *,
    usage: dict | None = None,
    actual: dict | None = None,
) -> bool:
    """在新事务内锁定任务并写入终态。

    只允许运行中任务完成一次；按实际保存张数结算额度。没有图片即失败并
    释放预留，旧调用方传入 uncertain 时也统一转为失败，不新增待确认终态。
    上游返回的用量与实际参数只作为快照保存，缺失时保持为空字典。"""
    if status == Job.Status.UNCERTAIN:
        status = Job.Status.FAILED
    with factory.begin() as db:
        current = db.scalar(select(Job).where(Job.id == job.id).with_for_update())
        if current is None or current.status != Job.Status.RUNNING:
            log_event(
                LOGGER,
                logging.WARNING,
                "job.settlement_skipped",
                "任务已结束或不存在，跳过重复结算",
                job_id=str(job.id),
                status=status,
                reason="not_running",
            )
            return False
        settle_quota(db, current, len(assets))
        db.add_all(assets)
        now = utc_now()
        current.status = status
        current.error = error[:500]
        current.usage = usage or {}
        current.actual = actual or {}
        current.finished_at = now
        current.expires_at = now + RETENTION
    log_event(
        LOGGER,
        logging.INFO if status == Job.Status.SUCCEEDED else logging.WARNING,
        "job.settled",
        "生成任务终态已保存",
        job_id=str(job.id),
        status=status,
        requested_count=job.count,
        generated_count=len(assets),
        partial=status == Job.Status.SUCCEEDED and len(assets) < job.count,
        quota_settlement="settled",
    )
    return True


def submit_to_channel(job: Job, settings: Settings):
    """读取当前渠道配置与任务参考图，转换为统一提供商契约；不在这里选择或重试渠道。"""
    if not job.user.is_active:
        log_event(
            LOGGER,
            logging.WARNING,
            "job.channel_rejected",
            "生成账号已停用",
            reason="inactive_user",
        )
        raise ProviderError("该账号已停用，生成任务已取消。")

    channel = job.channel
    if channel is None or not channel.enabled or not channel.api_key_ciphertext:
        log_event(
            LOGGER,
            logging.WARNING,
            "job.channel_rejected",
            "生图渠道不可用",
            reason="unavailable_channel",
        )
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
        mask = (
            ReferenceImage(
                data=mask_path(settings.media_root, job).read_bytes(),
                filename=mask_path(settings.media_root, job).name,
                content_type="image/png",
            )
            if job.mask_extension
            else None
        )
        markup = (
            ReferenceImage(
                data=markup_path(settings.media_root, job).read_bytes(),
                filename=markup_path(settings.media_root, job).name,
                content_type="image/png",
            )
            if job.markup_extension
            else None
        )
    except (ValueError, OSError, KeyError) as exc:
        log_event(
            LOGGER,
            logging.ERROR,
            "job.input_unavailable",
            "无法读取任务参考图、遮罩图或渠道加密配置",
            exc_info=True,
            reason="reference_or_channel_unreadable",
            errno=getattr(exc, "errno", None),
        )
        raise ProviderError("无法读取参考图、遮罩图或渠道配置，请检查后重试。") from exc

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
        output_format=job.output_format,
        output_compression=job.output_compression,
        complexity=job.complexity,
        moderation=job.moderation,
        input_fidelity=job.input_fidelity,
        mask=mask,
        markup=markup,
        safety_identifier=safety_identifier(settings.secret_key, job.user_id),
        # 尺寸在提交阶段已按渠道能力校验；执行阶段只允许该任务自身已批准的尺寸。
        configured_sizes=(job.size,),
        timeout_seconds=settings.generation_timeout_seconds,
        **(
            {"references": references}
            if len(references) > 1
            else {
                "reference": references[0] if references else None,
            }
        ),
    )


def _process_job(factory: sessionmaker[Session], settings: Settings, job: Job) -> None:
    """执行一次已领取任务，安全保存结果并尝试终态结算。

    上游返回成功仍可能写盘失败，因此只用成功落盘的图片结算。超时、异常
    或没有可读取图片均结束为失败；仅用户点击重新生成时创建新请求。"""
    # 领取后的 ORM 对象不跟随其他事务更新，调用上游前必须重新读取账号状态。
    with factory() as db:
        job.user.is_active = bool(db.scalar(select(User.is_active).where(User.id == job.user_id)))
    assets = []
    succeeded = False

    def expired():
        """网络之外的解码、写盘也计入总等待时间，不能接受超时后才拿到的图片。"""
        return job.started_at is not None and utc_now() >= job.started_at + timedelta(
            seconds=settings.generation_timeout_seconds
        )

    try:
        try:
            results = submit_to_channel(job, settings)
        except ProviderUncertain as exc:
            log_event(
                LOGGER,
                logging.WARNING,
                "job.provider_failed",
                "上游未返回可用图片，任务失败并释放预留额度",
                reason="provider_uncertain",
                error_type=type(exc).__name__,
            )
            # 适配器已经完成上游错误脱敏，不能再将具体原因替换成通用失败文案。
            mark_finished(factory, job, Job.Status.FAILED, exc.message or FAILED_MESSAGE)
            return
        except ProviderError as exc:
            log_event(
                LOGGER,
                logging.WARNING,
                "job.provider_failed",
                "上游生成确定失败，按实际成功张数结算",
                reason="provider_rejected",
                error_type=type(exc).__name__,
            )
            mark_finished(factory, job, Job.Status.FAILED, exc.message)
            return
        except Exception:
            log_event(
                LOGGER,
                logging.ERROR,
                "job.provider_exception",
                "生图调用发生未预期异常，任务失败并释放预留额度",
                exc_info=True,
                reason="unexpected_provider_error",
            )
            mark_finished(factory, job, Job.Status.FAILED, FAILED_MESSAGE)
            return

        if expired():
            mark_finished(factory, job, Job.Status.FAILED, "生成超时，请点击“重新生成”再次尝试。")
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
        except Exception as exc:
            log_event(
                LOGGER,
                logging.ERROR,
                "job.storage_failed",
                "生成结果保存失败",
                exc_info=True,
                generated_count=len(assets),
                errno=getattr(exc, "errno", None),
            )
        if expired():
            mark_finished(factory, job, Job.Status.FAILED, "生成超时，请点击“重新生成”再次尝试。")
        elif assets:
            message = (
                "部分图片未生成或保存成功，额度已按成功张数结算。"
                if len(assets) < job.count
                else ""
            )
            if mark_finished(
                factory,
                job,
                Job.Status.SUCCEEDED,
                message,
                assets,
                usage=getattr(results, "usage", None),
                actual=getattr(results, "actual", None),
            ):
                succeeded = True
                assets.clear()
        else:
            mark_finished(
                factory, job, Job.Status.FAILED, "生成图片保存失败，请点击“重新生成”再次尝试。"
            )
    except DBAPIError:
        # COMMIT 响应丢失时元数据可能已提交，不能误删已经属于成功任务的图片。
        assets.clear()
        raise
    finally:
        for asset in assets:
            remove_file(asset_path(settings.media_root, asset))
        # 失败时保留原参考图供一键重试；七日清理仍会统一删除整个任务目录。
        if succeeded:
            for path in reference_paths(settings.media_root, job):
                remove_file(path)


def process_job(factory: sessionmaker[Session], settings: Settings, job: Job) -> None:
    """为同一任务的渠道、图片落盘和终态日志绑定关联标识，并记录完整处理耗时。"""
    started = monotonic()
    with log_context(
        job_id=str(job.id),
        channel_id=str(job.channel_id),
        user_id=str(job.user_id),
        model=job.upstream_model,
        submission_id=str(job.request_id),
    ):
        log_event(
            LOGGER,
            logging.INFO,
            "job.processing_started",
            "开始处理生成任务",
            requested_count=job.count,
            reference_count=len(job.reference_images)
            if isinstance(job.reference_images, list) and job.reference_images
            else int(bool(job.reference_extension)),
        )
        try:
            _process_job(factory, settings, job)
        except Exception:
            log_event(
                LOGGER,
                logging.ERROR,
                "job.processing_failed",
                "任务执行或终态结算异常",
                exc_info=True,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        log_event(
            LOGGER,
            logging.INFO,
            "job.processing_finished",
            "本次任务处理已结束",
            duration_ms=round((monotonic() - started) * 1000, 2),
        )


def clean_storage(factory, settings) -> None:
    """统一清理任务媒体、认证限流、会话和验证码；长期素材不在范围内。"""
    started = monotonic()
    now = utc_now()
    clean_stale_jobs(
        factory,
        settings.media_root,
        now,
        timeout_seconds=settings.generation_timeout_seconds,
        queue_timeout_seconds=settings.queue_timeout_seconds,
    )
    with factory.begin() as db:
        clean_expired_jobs(db, settings.media_root, now)
        clean_orphan_directories(db, settings.media_root, now)
        clean_expired_challenges(db, now)
        attempts = db.execute(
            delete(AuthAttempt).where(AuthAttempt.window_start < now - timedelta(days=1))
        )
        sessions = db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    removed_attempts = max(attempts.rowcount, 0)
    removed_sessions = max(sessions.rowcount, 0)
    log_event(
        LOGGER,
        logging.INFO if removed_attempts or removed_sessions else logging.DEBUG,
        "cleanup.authentication_completed",
        "认证过期数据清理完成",
        auth_attempts_removed=removed_attempts,
        sessions_removed=removed_sessions,
        duration_ms=round((monotonic() - started) * 1000, 2),
    )


def process_next_job(factory, settings) -> bool:
    """领取并执行最多一个任务，返回是否领取成功，便于 CLI 单次运行和隔离测试。"""
    with factory() as db:
        job = claim_job(db)
    if job is None:
        return False
    process_job(factory, settings, job)
    return True


def run_worker(factory, settings) -> None:
    """按空闲线程数领取任务，每分钟清理，收到退出信号后等待在途任务完成。"""
    stop = Event()

    def request_stop(signum, _frame):
        """收到退出信号后停止领取，已领取任务继续执行。"""
        if not stop.is_set():
            log_event(
                LOGGER,
                logging.INFO,
                "worker.stop_requested",
                "收到停止信号，等待当前任务结束",
                signal=signal.Signals(signum).name,
            )
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    next_cleanup = 0.0
    concurrency = settings.worker_concurrency
    log_event(
        LOGGER,
        logging.INFO,
        "worker.polling_started",
        "Worker开始领取任务",
        poll_seconds=1,
        concurrency=concurrency,
    )
    try:
        with ThreadPoolExecutor(
            max_workers=concurrency, thread_name_prefix="generation-job"
        ) as pool:
            active = set()
            while not stop.is_set():
                try:
                    if monotonic() >= next_cleanup:
                        clean_storage(factory, settings)
                        next_cleanup = monotonic() + 60
                    while not stop.is_set() and len(active) < concurrency:
                        with factory() as db:
                            job = claim_job(db)
                        if job is None:
                            break
                        active.add(pool.submit(process_job, factory, settings, job))
                except (DBAPIError, OSError) as exc:
                    log_event(
                        LOGGER,
                        logging.ERROR,
                        "worker.iteration_failed",
                        "Worker本轮调度失败，稍后继续轮询",
                        exc_info=True,
                        retry_after_seconds=2,
                        errno=getattr(exc, "errno", None),
                    )
                    stop.wait(2)

                if not active:
                    stop.wait(1)
                    continue
                finished, active = wait(active, timeout=1, return_when=FIRST_COMPLETED)
                for future in finished:
                    try:
                        future.result()
                    except Exception:
                        log_event(
                            LOGGER,
                            logging.ERROR,
                            "worker.job_failed",
                            "在途任务执行异常，Worker继续处理队列",
                            exc_info=True,
                        )
    finally:
        log_event(LOGGER, logging.INFO, "worker.polling_stopped", "Worker任务轮询已停止")
