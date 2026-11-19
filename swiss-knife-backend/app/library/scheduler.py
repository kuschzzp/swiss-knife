"""Worker 中独立运行素材订阅轮询，外部素材站的慢请求不会阻塞生图队列。"""

import logging
from contextlib import contextmanager
from threading import Event, Thread

from app.library.sources import sync_due_sources

LOGGER = logging.getLogger(__name__)


@contextmanager
def run_source_scheduler(factory):
    """每轮只处理一个来源，关闭时等待有限时长的在途请求结束再释放数据库。"""
    stopped = Event()

    def poll():
        while not stopped.is_set():
            try:
                processed = sync_due_sources(factory, limit=1)
            except Exception:
                # 来源地址和响应正文可能带私密参数，日志只记录固定事件名称。
                LOGGER.warning("素材订阅调度暂时失败，将在下一轮重试。")
                processed = 0
            stopped.wait(1 if processed else 60)

    thread = Thread(target=poll, name="material-source-scheduler", daemon=False)
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join()
