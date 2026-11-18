"""后端 Web 启动入口：在 PyCharm 直接运行本文件，或执行 python backend/main.py。

首次开发可执行 --init-env 创建仅保存在本机的配置。生成任务由旁边的
run_worker.py 独立处理；本文件只启动 HTTP 服务，不把后台任务塞进 Web 进程。
"""

import argparse
import os
import re
import secrets
from pathlib import Path

BACKEND_DIRECTORY = Path(__file__).resolve().parent
PROJECT_DIRECTORY = BACKEND_DIRECTORY.parent


def initialize_environment(destination: Path = PROJECT_DIRECTORY / ".env") -> None:
    """生成可直接本地开发的私有配置，保留现有配置、避免默认共享密码。

    文件用独占创建和 0600 权限写入，已存在时拒绝覆盖。这里仅创建配置；
    数据库与初始管理员仍由应用现有生命周期统一初始化。
    """
    from cryptography.fernet import Fernet

    template = (PROJECT_DIRECTORY / ".env.example").read_text(encoding="utf-8")
    values = {
        "DATABASE_URL": "sqlite:///./studio.sqlite3",
        "STUDIO_SECRET_KEY": secrets.token_urlsafe(48),
        "STUDIO_CHANNEL_KEY": Fernet.generate_key().decode(),
        "STUDIO_ADMIN_USERNAME": "studio-admin",
        "STUDIO_ADMIN_PASSWORD": secrets.token_urlsafe(18),
    }
    for key, value in values.items():
        template = re.sub(rf"^{key}=.*$", f"{key}={value}", template, flags=re.MULTILINE)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(template)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def main() -> None:
    """解析本地启动参数，固定工作目录后交给 Uvicorn 管理应用生命周期。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    parser.add_argument("--port", default=8000, type=int, help="HTTP端口，默认8000")
    parser.add_argument("--reload", action="store_true", help="开发时监听代码变化并重启")
    parser.add_argument("--init-env", action="store_true", help="首次创建本机.env，不启动服务")
    options = parser.parse_args()
    if options.init_env:
        try:
            initialize_environment()
        except FileExistsError:
            parser.error("根目录.env已存在，已保留原配置；如需调整请直接编辑该文件。")
        print("已创建根目录.env。初始管理员账号与随机密码请在本机.env中查看。")
        print("现在可以直接运行 backend/main.py 启动Web，再运行 backend/run_worker.py。")
        return
    if not 1 <= options.port <= 65535:
        parser.error("端口必须在1到65535之间。")

    # Web与Worker从同一工作目录解析相对SQLite路径，避免连到两个不同数据库。
    os.chdir(BACKEND_DIRECTORY)
    import uvicorn

    from app.settings import Settings

    try:
        Settings().validate_runtime()
    except RuntimeError as error:
        parser.error(f"启动配置未准备好：{error}。首次使用可执行 --init-env。")
    uvicorn.run(
        "app.main:app",
        app_dir=str(BACKEND_DIRECTORY),
        host=options.host,
        port=options.port,
        reload=options.reload,
        reload_dirs=[str(BACKEND_DIRECTORY / "app")] if options.reload else None,
    )


if __name__ == "__main__":
    main()
