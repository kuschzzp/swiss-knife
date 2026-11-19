"""首次本地启动的配置引导：随机密钥、私有权限和不覆盖的原子发布。

Web/Worker 可同时首次启动。先在同一目录写好临时文件，再通过硬链接原子
发布，保证另一进程只会看到完整的 .env；已有配置保持原样。容器由环境变量
提供配置且不包含源码模板时，不尝试写入容器根目录。
"""

import os
import re
import secrets
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.configuration import ConfigurationError
from app.core.paths import PROJECT_ROOT


def initialize_environment(
    destination: Path = PROJECT_ROOT / ".env",
    template_path: Path = PROJECT_ROOT / ".env.example",
) -> None:
    """从模板生成配置；显式初始化遇到已有文件即拒绝，不修改原密钥和数据库设置。"""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("配置文件已存在。")
    try:
        template = template_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigurationError("ENV_TEMPLATE", "找不到 .env.example 配置模板。") from None
    generated = {
        "STUDIO_SECRET_KEY": secrets.token_urlsafe(48),
        "STUDIO_CHANNEL_KEY": Fernet.generate_key().decode(),
        "STUDIO_ADMIN_PASSWORD": secrets.token_urlsafe(18),
    }
    for key, value in generated.items():
        template, count = re.subn(rf"^{key}=.*$", f"{key}={value}", template, flags=re.MULTILINE)
        if count > 1:
            raise ConfigurationError("ENV_TEMPLATE", "配置模板包含重复的密钥字段，请检查模板。")
        if count == 0:
            template = template.rstrip("\n") + f"\n{key}={value}\n"

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".env.initialize-",
            dir=destination.parent,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            os.fchmod(output.fileno(), 0o600)
            output.write(template)
            output.flush()
            os.fsync(output.fileno())
        # os.replace 会覆盖并发进程的文件；link 遇到已存在目标会失败，不覆盖任何内容。
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def ensure_environment(
    destination: Path = PROJECT_ROOT / ".env",
    template_path: Path = PROJECT_ROOT / ".env.example",
) -> bool:
    """普通启动时缺失才创建；返回是否由本进程创建，环境变量部署不生成配置文件。"""
    if destination.exists() or destination.is_symlink():
        if not destination.is_file():
            raise ConfigurationError("ENV_FILE", ".env 路径不是有效的配置文件。")
        return False
    if not template_path.is_file():
        if any(
            os.environ.get(name)
            for name in (
                "STUDIO_SECRET_KEY",
                "STUDIO_CHANNEL_KEY",
                "DATABASE_TYPE",
                "DATABASE_URL",
            )
        ):
            # 是否完整仍由 Settings 校验，不在这里猜测数据库类型或补全外部配置。
            return False
        raise ConfigurationError(
            "ENV_TEMPLATE", "缺少 .env.example；请提供配置模板或通过环境变量配置服务。"
        )
    try:
        initialize_environment(destination, template_path)
    except FileExistsError:
        # 另一个启动进程已经完整发布，直接使用它的配置。
        return False
    return True
