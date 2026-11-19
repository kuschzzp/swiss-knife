"""显式数据库类型注册与地址校验；类型不能由连接地址静默推断。"""

from typing import Literal

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from app.core.configuration import ConfigurationError
from app.persistence.backends.base import DatabaseBackend
from app.persistence.backends.postgresql import BACKEND as POSTGRESQL
from app.persistence.backends.sqlite import BACKEND as SQLITE

DatabaseType = Literal["sqlite", "postgresql"]

# 新增方言时在这里注册对应适配器，并更新明确的配置类型；调用方无需加 if/else。
BACKENDS: dict[str, DatabaseBackend] = {
    SQLITE.name: SQLITE,
    POSTGRESQL.name: POSTGRESQL,
}


def get_backend(database_type: str) -> DatabaseBackend:
    """拒绝未注册类型，不接受拼写别名，也不回退到其他数据库。"""
    backend = BACKENDS.get(database_type)
    if backend is None:
        raise ConfigurationError("DATABASE_TYPE", "数据库类型只能为 sqlite 或 postgresql。")
    return backend


def resolve_database_url(database_type: str, database_url: str) -> URL:
    """检查类型与驱动一致并规范化驱动，不连接数据库，也不把原地址写入错误。"""
    backend = get_backend(database_type)
    if not isinstance(database_url, str) or not database_url.strip():
        raise ConfigurationError("DATABASE_URL", "数据库连接地址不能为空，请填写 DATABASE_URL。")
    try:
        url = make_url(database_url)
    except (ArgumentError, TypeError, ValueError):
        raise ConfigurationError(
            "DATABASE_URL", "数据库连接地址格式无效，请检查 DATABASE_URL。"
        ) from None
    if url.drivername not in backend.drivers:
        raise ConfigurationError(
            "DATABASE_URL",
            "数据库连接地址的驱动必须与 DATABASE_TYPE 一致，并使用受支持的同步驱动。",
        )
    if backend.url_validator is not None:
        backend.url_validator(url)
    return url.set(drivername=backend.default_driver)
