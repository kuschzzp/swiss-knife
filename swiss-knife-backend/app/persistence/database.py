"""数据库基础设施：统一 UTC、引擎适配、请求会话和方言特定插入。

生产使用 PostgreSQL；SQLite 仅用于本地开发和隔离测试，通过提前取得写锁
保护同一进程内的额度读写，不能代替 PostgreSQL 的生产并发锁验证。"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import DateTime, Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.persistence.backends import get_backend, resolve_database_url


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


def build_engine(database_url: str, database_type: str = "sqlite") -> Engine:
    """按显式类型选择注册适配器；创建引擎之前拒绝类型与地址不一致。"""
    backend = get_backend(database_type)
    url = resolve_database_url(database_type, database_url)
    return backend.engine_factory(url)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """创建可跨提交读取已加载值的会话工厂；调用方必须显式管理会话关闭。"""
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """为一个 HTTP 请求提供会话并保证关闭；业务服务决定何时提交或回滚。"""
    with request.app.state.session_factory() as session:
        yield session


def upsert_insert(db: Session, table):
    """选择 PostgreSQL 或 SQLite 的原子插入语法，统一处理计数行初始化的并发冲突。"""
    return get_backend(db.get_bind().dialect.name).insert_factory(table)
