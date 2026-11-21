"""Web 和 Worker 共用的运行配置装配，不启动服务或数据库连接。

先按需生成本地配置，再读取类型明确的 Settings 并装配控制台日志。
配置错误只暴露字段名和固定原因，不回显 URL、密码等原始值。
"""

import logging

from app.core.configuration import configuration_error_fields
from app.core.environment import ensure_environment
from app.core.logging import configure_logging, log_event
from app.core.settings import Settings

LOGGER = logging.getLogger("app.bootstrap")


def prepare_runtime(service: str) -> tuple[Settings, dict]:
    """为入口准备同一套配置和日志；失败时保持清楚的字段提示并以非零状态退出。"""
    configure_logging(service=service)
    try:
        created = ensure_environment()
        settings = Settings()
    except Exception as error:
        log_event(
            LOGGER,
            logging.ERROR,
            "config.invalid",
            "无法准备运行配置",
            exc_info=True,
            **configuration_error_fields(error),
        )
        raise SystemExit(1) from None

    config = configure_logging(
        settings.log_level,
        settings.log_format,
        service,
        (settings.secret_key, settings.channel_key, settings.admin_password),
        color=settings.log_color,
    )
    if created:
        log_event(
            LOGGER,
            logging.INFO,
            "config.created",
            "已自动创建根目录.env；初始管理员账号与随机密码请在本机该文件中查看",
        )
    try:
        settings.validate_runtime()
    except Exception as error:
        log_event(
            LOGGER,
            logging.ERROR,
            "config.invalid",
            "运行配置校验失败，请修正对应字段",
            exc_info=True,
            **configuration_error_fields(error),
        )
        raise SystemExit(1) from None
    log_event(
        LOGGER,
        logging.INFO,
        "config.loaded",
        "运行配置已就绪",
        database_type=settings.database_type,
    )
    return settings, config
