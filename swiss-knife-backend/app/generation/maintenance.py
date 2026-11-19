"""Web 生命周期内独立回收超时任务，Worker 停止或阻塞时也能结束前台等待。"""

import logging
from contextlib import asynccontextmanager

import anyio

from app.core.logging import log_event
from app.core.timeouts import JOB_SWEEP_INTERVAL_SECONDS
from app.generation.retention import clean_stale_jobs
from app.persistence.database import utc_now

LOGGER = logging.getLogger(__name__)


def sweep_timeouts(factory, settings):
    """只回收超时任务与其临时参考图，不执行较重的七日媒体目录扫描。"""
    clean_stale_jobs(
        factory,
        settings.media_root,
        utc_now(),
        timeout_seconds=settings.generation_timeout_seconds,
        queue_timeout_seconds=settings.queue_timeout_seconds,
    )


@asynccontextmanager
async def monitor_job_timeouts(factory, settings):
    """后台周期检查，关闭时等待本轮数据库操作结束后再释放连接池。"""

    async def watch():
        while True:
            try:
                # 数据库操作放在线程池，避免阻塞 Web 事件循环；取消时不丢弃在途事务。
                await anyio.to_thread.run_sync(sweep_timeouts, factory, settings)
            except Exception:
                log_event(
                    LOGGER,
                    logging.ERROR,
                    "cleanup.timeout_sweep_failed",
                    "任务超时检查失败，将在下一轮重试",
                    exc_info=True,
                )
            await anyio.sleep(JOB_SWEEP_INTERVAL_SECONDS)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(watch)
        try:
            yield
        finally:
            tasks.cancel_scope.cancel()
