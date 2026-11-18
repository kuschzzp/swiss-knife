"""图片任务 Worker 启动入口：在 PyCharm 直接运行本文件。

Web只接收请求并建立任务，Worker领取并执行任务。需要生图时同时运行
backend/main.py 与本文件；--once 仅处理至多一个任务并退出，适合定向调试。
"""

import os
from pathlib import Path


def main() -> None:
    """与Web使用相同工作目录，复用已有Worker的参数、停止信号和连接回收。"""
    os.chdir(Path(__file__).resolve().parent)
    from app.worker import main as run_worker

    run_worker()


if __name__ == "__main__":
    main()
