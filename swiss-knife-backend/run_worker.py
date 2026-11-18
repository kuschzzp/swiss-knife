"""独立图片任务进程的唯一启动入口，可在 PyCharm 运行或执行 python run_worker.py。

实际领取、执行、结算和清理实现位于 generation.execution；Web 与 Worker
共用同一份配置和数据库迁移逻辑，关闭进程时始终释放数据库连接池。
"""

import argparse
import logging
import os
from pathlib import Path

from app.core.settings import Settings
from app.generation.execution import clean_storage, process_next_job, run_worker
from app.persistence.database import build_engine, build_session_factory
from app.persistence.schema import bootstrap_database


def main() -> None:
    """解析命令行参数并管理数据库引擎生命周期；执行结束始终释放连接资源。"""
    # 与 Web 使用同一工作目录，保证相对 SQLite 地址指向同一个数据库。
    os.chdir(Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser(description="执行生图任务并定时清理过期图片。")
    parser.add_argument(
        "--once", action="store_true", help="清理过期数据，最多执行一个排队任务后退出"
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
