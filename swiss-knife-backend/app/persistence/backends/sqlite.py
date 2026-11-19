"""SQLite 本地与测试适配：串行写事务、外键以及内存数据库连接共享。"""

from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import URL
from sqlalchemy.pool import StaticPool

from app.core.configuration import ConfigurationError
from app.persistence.backends.base import DatabaseBackend


def validate_sqlite_url(url: URL) -> None:
    """SQLite 仅接受本地文件或内存地址，拒绝误填的远程主机和登录凭据。"""
    if any(value is not None for value in (url.username, url.password, url.host, url.port)):
        raise ConfigurationError(
            "DATABASE_URL", "SQLite 地址只应填写本地文件路径或内存地址，不能包含远程主机或账号。"
        )


def create_sqlite_engine(url: URL) -> Engine:
    """保留显式 BEGIN IMMEDIATE，避免先读取额度后才争抢 SQLite 写锁。"""
    options: dict[str, Any] = {"connect_args": {"check_same_thread": False, "timeout": 20}}
    if url.database in {None, "", ":memory:"}:
        options["poolclass"] = StaticPool
    engine = create_engine(url, hide_parameters=True, **options)

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        """接管事务起点并启用外键，使本地开发和测试遵守引用约束。"""
        connection.isolation_level = None
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def reserve_sqlite_writer(connection):
        """在读取额度前取得写锁；该措施不能代替 PostgreSQL 的行锁验证。"""
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


BACKEND = DatabaseBackend(
    name="sqlite",
    drivers=frozenset({"sqlite", "sqlite+pysqlite"}),
    default_driver="sqlite+pysqlite",
    engine_factory=create_sqlite_engine,
    insert_factory=insert,
    url_validator=validate_sqlite_url,
)
