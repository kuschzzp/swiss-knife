"""数据库基础设施：统一 UTC、引擎适配、请求会话和方言特定插入。

生产使用 PostgreSQL；SQLite 仅用于本地开发和隔离测试，通过提前取得写锁
保护同一进程内的额度读写，不能代替 PostgreSQL 的生产并发锁验证。"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import DateTime, Engine, create_engine, event
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator


class Base(DeclarativeBase):
    """所有核心及功能 ORM 模型共用的元数据基类，迁移时据此创建缺失表。"""

    pass


class UTCDateTime(TypeDecorator[datetime]):
    """把 PostgreSQL 和 SQLite 的时间返回差异收敛为带时区 UTC 时间。"""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        """拒绝没有时区的写入时间，并转换成 UTC，避免不同部署时区造成比较歧义。"""
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("A timestamp must include a timezone.")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        """恢复数据库时间的 UTC 时区；兼容 SQLite 返回无时区时间的行为。"""
        if value is None:
            return None
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def utc_now() -> datetime:
    """返回带 UTC 时区的当前时间，作为过期、保留期和任务计时的统一时间源。"""
    return datetime.now(UTC)


def build_engine(database_url: str) -> Engine:
    """创建受支持方言的数据库引擎，并对本地 SQLite 设置外键与显式事务行为。"""
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername == "postgresql+psycopg":
        return create_engine(url, pool_pre_ping=True, hide_parameters=True)
    if url.drivername not in {"sqlite", "sqlite+pysqlite"}:
        raise RuntimeError("DATABASE_URL must use PostgreSQL (psycopg) or SQLite.")

    options: dict[str, Any] = {"connect_args": {"check_same_thread": False, "timeout": 20}}
    if url.database in {None, "", ":memory:"}:
        options["poolclass"] = StaticPool
    engine = create_engine(url, hide_parameters=True, **options)

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        """接管 SQLite 事务起点并启用外键，保证测试中的引用关系与生产约束一致。"""
        connection.isolation_level = None
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def reserve_sqlite_writer(connection):
        # SQLite 仅用于本地开发；必须在读取计数器前串行化写事务。
        """在读取额度前预留 SQLite 写锁；这是本地串行化措施，不是生产行锁替代方案。"""
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """创建可跨提交读取已加载值的会话工厂；调用方必须显式管理会话关闭。"""
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """为一个 HTTP 请求提供会话并保证关闭；业务服务决定何时提交或回滚。"""
    with request.app.state.session_factory() as session:
        yield session


def upsert_insert(db: Session, table):
    """选择 PostgreSQL 或 SQLite 的原子插入语法，统一处理计数行初始化的并发冲突。"""
    if db.get_bind().dialect.name == "postgresql":
        return postgres_insert(table)
    return sqlite_insert(table)
