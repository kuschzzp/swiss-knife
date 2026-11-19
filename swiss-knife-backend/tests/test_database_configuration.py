"""显式数据库选择、配置错误脱敏和适配器事务/插入契约，不依赖远程数据库。"""

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.configuration import ConfigurationError, configuration_error_fields
from app.core.paths import BACKEND_DIRECTORY
from app.core.settings import Settings
from app.persistence.backends import get_backend, resolve_database_url
from app.persistence.database import build_engine, upsert_insert


def configured_settings(**overrides):
    """使用测试独有密钥，避免读取本机配置或写入真实站点数据库。"""
    return Settings(
        _env_file=None,
        secret_key="test-only-configuration-key-0000000000",
        channel_key=Fernet.generate_key().decode(),
        admin_password="test-only-initial-password",
        **overrides,
    )


def test_default_is_explicit_local_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_TYPE", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = configured_settings()
    assert settings.database_type == "sqlite"
    url = resolve_database_url(settings.database_type, settings.database_url)
    assert url.database == str(BACKEND_DIRECTORY / "studio.sqlite3")
    assert url.drivername == "sqlite+pysqlite"
    settings.validate_runtime()
    assert settings.database_url not in repr(settings)


@pytest.mark.parametrize("value", ["sqllite", "postgres", "mysql", "SQLITE", " sqlite "])
def test_database_type_accepts_only_two_standard_values(value):
    with pytest.raises(ValidationError) as caught:
        configured_settings(database_type=value)
    diagnostic = configuration_error_fields(caught.value)
    assert diagnostic["invalid_field"] in {"DATABASE_TYPE", "database_type"}
    assert "sqlite" in diagnostic["reason"] and "postgresql" in diagnostic["reason"]


@pytest.mark.parametrize(
    ("database_type", "url"),
    [
        ("sqlite", "postgresql://user:private-password@localhost/studio"),
        ("postgresql", "sqlite:///local.sqlite3"),
        ("postgresql", "postgresql+asyncpg://user:private-password@localhost/studio"),
        ("postgresql", ""),
        ("postgresql", "not-a-url-private-password"),
        ("sqlite", "sqlite://user:private-password@remote/studio"),
    ],
)
def test_mismatched_or_invalid_url_is_rejected_without_revealing_its_value(database_type, url):
    settings = configured_settings(database_type=database_type, database_url=url)
    with pytest.raises(ConfigurationError) as caught:
        settings.validate_runtime()
    assert caught.value.field == "DATABASE_URL"
    assert "private-password" not in str(caught.value)
    if url:
        assert url not in str(caught.value)
    assert "private-password" not in repr(settings)
    assert configuration_error_fields(caught.value)["invalid_field"] == "DATABASE_URL"


@pytest.mark.parametrize("driver", ["postgresql", "postgresql+psycopg"])
def test_postgresql_configuration_selects_psycopg_without_connecting(driver):
    settings = configured_settings(
        database_type="postgresql",
        database_url=f"{driver}://studio:private-password@127.0.0.1:1/studio",
    )
    settings.validate_runtime()
    engine = build_engine(settings.database_url, settings.database_type)
    try:
        assert engine.dialect.name == "postgresql" and engine.dialect.driver == "psycopg"
        assert engine.pool.checkedin() == 0  # 创建引擎与配置校验都不能尝试网络连接。
        assert engine.hide_parameters
        assert "private-password" not in repr(engine)
    finally:
        engine.dispose()


def test_unregistered_backend_is_not_silently_treated_as_sqlite():
    with pytest.raises(ConfigurationError) as caught:
        get_backend("unknown-private-value")
    assert caught.value.field == "DATABASE_TYPE"
    assert "unknown-private-value" not in str(caught.value)


def test_sqlite_keeps_shared_memory_foreign_keys_early_write_lock_and_atomic_insert():
    """适配器搬移不能破坏现有本地额度事务及幂等计数行写入。"""
    engine = build_engine("sqlite:///:memory:", "sqlite")
    statements = []
    event.listen(
        engine, "before_cursor_execute", lambda _c, _u, statement, *_: statements.append(statement)
    )
    metadata = MetaData()
    parent = Table("parent", metadata, Column("id", Integer, primary_key=True))
    child = Table(
        "child",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("parent_id", ForeignKey("parent.id"), nullable=False),
    )
    try:
        assert isinstance(engine.pool, StaticPool)
        metadata.create_all(engine)
        with Session(engine) as db:
            db.execute(upsert_insert(db, parent).values(id=1).on_conflict_do_nothing())
            db.execute(upsert_insert(db, parent).values(id=1).on_conflict_do_nothing())
            db.commit()
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.scalar(select(func.count()).select_from(parent)) == 1
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(child.insert().values(id=1, parent_id=999))
        assert "BEGIN IMMEDIATE" in statements
    finally:
        engine.dispose()


def test_required_key_errors_identify_the_field_without_returning_configuration_values():
    settings = configured_settings()
    settings.secret_key = "short"
    with pytest.raises(ConfigurationError) as caught:
        settings.validate_runtime()
    assert caught.value.field == "STUDIO_SECRET_KEY"
    settings.secret_key = "test-only-configuration-key-0000000000"
    settings.channel_key = "invalid-test-channel-key"
    with pytest.raises(ConfigurationError) as caught:
        settings.validate_runtime()
    assert caught.value.field == "STUDIO_CHANNEL_KEY"
    assert settings.channel_key not in str(caught.value)
