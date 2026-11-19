"""独立图片任务进程的唯一启动入口，可在 PyCharm 运行或执行 python run_worker.py。

实际领取、执行、结算和清理实现位于 generation.execution；Web 与 Worker
共用同一份配置和数据库迁移逻辑，关闭进程时始终释放数据库连接池。
"""

import argparse
import logging
import os
from pathlib import Path
from time import perf_counter

from app.core.bootstrap import prepare_runtime
from app.core.configuration import configuration_error_fields
from app.core.logging import log_event
from app.generation.execution import clean_storage, process_next_job, run_worker
from app.library.scheduler import run_source_scheduler
from app.persistence.database import build_engine, build_session_factory
from app.persistence.schema import bootstrap_database

LOGGER = logging.getLogger("app.worker")


def main() -> None:
    """解析命令行参数并管理数据库引擎生命周期；执行结束始终释放连接资源。"""
    # 与 Web 使用同一工作目录，保证相对 SQLite 地址指向同一个数据库。
    os.chdir(Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser(description="执行生图任务并定时清理过期图片。")
    parser.add_argument(
        "--once", action="store_true", help="清理过期数据，最多执行一个排队任务后退出"
    )
    options = parser.parse_args()
    settings, _config = prepare_runtime("worker")
    engine = None
    started = perf_counter()
    log_event(LOGGER, logging.INFO, "worker.starting", "Worker 正在初始化", once=options.once)
    try:
        settings.validate_runtime()
        engine = build_engine(settings.database_url, settings.database_type)
        bootstrap_database(engine, settings)
        factory = build_session_factory(engine)
        log_event(
            LOGGER,
            logging.INFO,
            "worker.ready",
            "Worker 初始化完成",
            database_backend=engine.dialect.name,
            media_root=settings.media_root,
            duration_ms=(perf_counter() - started) * 1000,
        )
        if options.once:
            clean_storage(factory, settings)
            processed = process_next_job(factory, settings)
            log_event(
                LOGGER,
                logging.INFO,
                "worker.once_completed",
                "Worker 单次执行结束",
                processed=processed,
            )
        else:
            with run_source_scheduler(factory):
                run_worker(factory, settings)
    except Exception as error:
        log_event(
            LOGGER,
            logging.ERROR,
            "worker.failed",
            "Worker 无法继续运行",
            exc_info=True,
            **configuration_error_fields(error),
        )
        raise SystemExit(1) from None
    finally:
        if engine is not None:
            engine.dispose()
        log_event(LOGGER, logging.INFO, "worker.stopped", "Worker 已释放数据库连接并停止")


if __name__ == "__main__":
    main()
