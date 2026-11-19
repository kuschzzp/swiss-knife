"""数据库适配注册入口，供配置校验、引擎和原子插入统一使用。"""

from app.persistence.backends.registry import (
    BACKENDS,
    DatabaseType,
    get_backend,
    resolve_database_url,
)

__all__ = ["BACKENDS", "DatabaseType", "get_backend", "resolve_database_url"]
