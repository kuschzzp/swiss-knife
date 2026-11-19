"""PostgreSQL 适配：固定 psycopg 驱动、连接存活检查及方言原子插入。"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import URL

from app.persistence.backends.base import DatabaseBackend


def create_postgresql_engine(url: URL) -> Engine:
    """只创建连接池，不在配置解析阶段联网；异常隐藏 SQL 参数。"""
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


BACKEND = DatabaseBackend(
    name="postgresql",
    drivers=frozenset({"postgresql", "postgresql+psycopg"}),
    default_driver="postgresql+psycopg",
    engine_factory=create_postgresql_engine,
    insert_factory=insert,
)
