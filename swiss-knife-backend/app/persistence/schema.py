"""数据库版本迁移、初始管理员与幂等种子数据初始化。

迁移与引导数据位于同一事务，PostgreSQL 使用 advisory lock 串行化多个 Web /
Worker 的同时启动；未知版本立即拒绝启动，防止旧程序误操作较新数据库。"""

import argparse

from sqlalchemy import Column, Integer, MetaData, Table, insert, inspect, select, update
from sqlalchemy.orm import Session

from app.auth.challenges import CaptchaChallenge
from app.auth.passwords import hash_password, normalize_username
from app.core.settings import Settings
from app.library.models import LIBRARY_TABLES
from app.library.sources import seed_sources
from app.library.templates import sync_existing_templates
from app.persistence.database import Base, build_engine
from app.persistence.models import (
    AdminEvent,
    CreditBalance,
    CreditEntry,
    RedemptionBatch,
    RedemptionCode,
    StudioPolicy,
    SystemConfig,
    User,
    UserQuotaOverride,
)
from app.persistence.rebuild import discard_previous_catalog, discard_retired_content

SCHEMA_VERSION = 15
SCHEMA_LOCK = 828_623_134_625
schema_revision = Table(
    "studio_schema_revision",
    MetaData(),
    Column("id", Integer, primary_key=True),
    Column("version", Integer, nullable=False),
)


def initialize_admin(db: Session, settings: Settings) -> None:
    """只在尚无管理员时创建配置账号，拒绝把已有普通用户提升为超级管理员。"""
    username = normalize_username(settings.admin_username)
    username_key = username.casefold()
    existing = db.scalar(select(User).where(User.username_key == username_key))
    if existing is not None:
        if not existing.is_superuser:
            raise RuntimeError(
                "STUDIO_ADMIN_USERNAME belongs to a regular account. Choose the existing admin username."
            )
        return

    if db.scalar(select(User.id).where(User.is_superuser.is_(True)).limit(1)) is not None:
        raise RuntimeError("STUDIO_ADMIN_USERNAME must match the existing administrator.")

    try:
        password_hash = hash_password(settings.admin_password)
    except ValueError as exc:
        raise RuntimeError(
            "Set STUDIO_ADMIN_PASSWORD to a valid password for the initial administrator."
        ) from exc
    db.add(
        User(
            username=username,
            username_key=username_key,
            password_hash=password_hash,
            is_superuser=True,
        )
    )


def bootstrap_database(engine, settings: Settings) -> None:
    """在单个事务与全局迁移锁下完成版本升级、初始管理员和幂等种子写入。"""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK,))
        schema_revision.create(connection, checkfirst=True)
        revision = connection.scalar(
            select(schema_revision.c.version).where(schema_revision.c.id == 1)
        )
        if revision is None:
            Base.metadata.create_all(connection)
        elif revision not in (*range(1, SCHEMA_VERSION), SCHEMA_VERSION):
            raise RuntimeError(
                f"Unsupported studio schema revision {revision}; expected {SCHEMA_VERSION}."
            )
        if revision == 1:
            connection.exec_driver_sql(
                "ALTER TABLE channels ADD COLUMN priority INTEGER NOT NULL DEFAULT 0"
            )
            connection.exec_driver_sql(
                "ALTER TABLE prompt_templates ADD COLUMN example_image VARCHAR(100) NOT NULL DEFAULT ''"
            )
            connection.exec_driver_sql(
                "ALTER TABLE jobs ADD COLUMN channel_name VARCHAR(100) NOT NULL DEFAULT ''"
            )
            connection.exec_driver_sql(
                "UPDATE jobs SET channel_name = COALESCE("
                "(SELECT name FROM channels WHERE channels.id = jobs.channel_id), '')"
            )
        if revision in (1, 2):
            connection.exec_driver_sql(
                "ALTER TABLE image_models ADD COLUMN quality_options JSON NOT NULL DEFAULT '[]'"
            )
            connection.exec_driver_sql(
                "ALTER TABLE image_models ADD COLUMN background_options JSON NOT NULL DEFAULT '[]'"
            )
            connection.exec_driver_sql(
                "ALTER TABLE jobs ADD COLUMN quality VARCHAR(10) NOT NULL DEFAULT 'auto'"
            )
            connection.exec_driver_sql(
                "ALTER TABLE jobs ADD COLUMN background VARCHAR(12) NOT NULL DEFAULT 'auto'"
            )
            connection.execute(
                update(schema_revision)
                .where(schema_revision.c.id == 1)
                .values(version=SCHEMA_VERSION)
            )

        # 版本7按用户要求重建公共素材目录，不兼容或导入旧快照及收藏关联。
        if revision is not None and revision < 7:
            discard_previous_catalog(connection)
        for table in LIBRARY_TABLES:
            table.create(connection, checkfirst=True)
        # 版本5只增加短期注册验证码表，不改变旧用户、任务及素材结构。
        CaptchaChallenge.__table__.create(connection, checkfirst=True)
        # 版本6扩展有序参考图与多图配方；旧单图字段继续兼容读取。
        if revision is not None and revision < 6:
            additions = {
                "jobs": [("reference_images", "JSON NOT NULL DEFAULT '[]'")],
                "library_personal_assets": [
                    ("image_revision", "VARCHAR(36)"),
                ],
                "library_recipes": [
                    ("reference_asset_ids", "JSON NOT NULL DEFAULT '[]'"),
                    ("reference_descriptions", "JSON NOT NULL DEFAULT '[]'"),
                    ("required_reference_count", "INTEGER NOT NULL DEFAULT 0"),
                ],
            }
            for table, fields in additions.items():
                existing = {column["name"] for column in inspect(connection).get_columns(table)}
                for name, definition in fields:
                    if name not in existing:
                        connection.exec_driver_sql(
                            f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                        )
        # 版本8只增加私人头像引用，不重建已有账号、任务或公共素材。
        if revision is not None and revision < 8:
            columns = {column["name"] for column in inspect(connection).get_columns("users")}
            if "avatar_image" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE users ADD COLUMN avatar_image VARCHAR(37) NOT NULL DEFAULT ''"
                )
        # 版本9为用户删除的终态任务保留匿名统计行；旧任务默认未删除。
        if revision is not None and revision < 9:
            columns = {column["name"] for column in inspect(connection).get_columns("jobs")}
            if "deleted_at" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE jobs ADD COLUMN deleted_at TIMESTAMP WITH TIME ZONE"
                )
            connection.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_jobs_deleted_at ON jobs (deleted_at)"
            )
        # 版本10补齐 OpenAI Images 官方参数：输出格式、压缩、复杂度、审核、
        # 输入保真度、遮罩/标记图、参考图上限及响应用量快照。
        if revision is not None and revision < 10:
            model_columns = {
                column["name"] for column in inspect(connection).get_columns("image_models")
            }
            model_additions = {
                "output_formats": "JSON NOT NULL DEFAULT '[]'",
                "supports_output_compression": "BOOLEAN NOT NULL DEFAULT FALSE",
                "complexity_options": "JSON NOT NULL DEFAULT '[]'",
                "moderation_options": "JSON NOT NULL DEFAULT '[]'",
                "supports_input_fidelity": "BOOLEAN NOT NULL DEFAULT FALSE",
                "supports_mask": "BOOLEAN NOT NULL DEFAULT FALSE",
                "supports_markup": "BOOLEAN NOT NULL DEFAULT FALSE",
                "supports_custom_size": "BOOLEAN NOT NULL DEFAULT FALSE",
                "max_references": "SMALLINT NOT NULL DEFAULT 8",
            }
            for name, definition in model_additions.items():
                if name not in model_columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE image_models ADD COLUMN {name} {definition}"
                    )
            connection.exec_driver_sql(
                "UPDATE image_models SET output_formats = '[\"png\"]' WHERE output_formats = '[]'"
            )
            job_columns = {column["name"] for column in inspect(connection).get_columns("jobs")}
            job_additions = {
                "output_format": "VARCHAR(8) NOT NULL DEFAULT 'png'",
                "output_compression": "SMALLINT",
                "complexity": "VARCHAR(8)",
                "moderation": "VARCHAR(8) NOT NULL DEFAULT 'auto'",
                "input_fidelity": "VARCHAR(8)",
                "mask_extension": "VARCHAR(4) NOT NULL DEFAULT ''",
                "mask_digest": "VARCHAR(64) NOT NULL DEFAULT ''",
                "markup_extension": "VARCHAR(4) NOT NULL DEFAULT ''",
                "markup_digest": "VARCHAR(64) NOT NULL DEFAULT ''",
                "usage": "JSON NOT NULL DEFAULT '{}'",
                "actual": "JSON NOT NULL DEFAULT '{}'",
            }
            for name, definition in job_additions.items():
                if name not in job_columns:
                    connection.exec_driver_sql(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
        # 版本11增量增加账号管理、个人额度与管理记录，保留既有账号和用量。
        if revision is not None and revision < 11:
            additions = {
                "users": {
                    "last_login_at": "TIMESTAMP WITH TIME ZONE",
                    "must_change_password": "BOOLEAN NOT NULL DEFAULT FALSE",
                    "ban_reason": "VARCHAR(500) NOT NULL DEFAULT ''",
                    "management_version": "INTEGER NOT NULL DEFAULT 1",
                },
                "studio_policy": {"version": "INTEGER NOT NULL DEFAULT 1"},
            }
            for table, fields in additions.items():
                columns = {column["name"] for column in inspect(connection).get_columns(table)}
                for name, definition in fields.items():
                    if name not in columns:
                        connection.exec_driver_sql(
                            f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                        )
            UserQuotaOverride.__table__.create(connection, checkfirst=True)
            AdminEvent.__table__.create(connection, checkfirst=True)
        # 版本12增加永久余额和一次性兑换码；旧在途任务仍按免费额度结算。
        if revision is not None and revision < 12:
            additions = {
                "daily_usage": {
                    "credit_used": "INTEGER NOT NULL DEFAULT 0 CHECK (credit_used BETWEEN 0 AND used)",
                    "credit_reserved": "INTEGER NOT NULL DEFAULT 0 CHECK (credit_reserved BETWEEN 0 AND reserved)",
                },
                "jobs": {
                    "credit_reserved": "SMALLINT NOT NULL DEFAULT 0 CHECK (credit_reserved BETWEEN 0 AND count)",
                    "quota_settled": "BOOLEAN NOT NULL DEFAULT FALSE",
                },
            }
            for table, fields in additions.items():
                columns = {column["name"] for column in inspect(connection).get_columns(table)}
                for name, definition in fields.items():
                    if name not in columns:
                        connection.exec_driver_sql(
                            f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                        )
            connection.exec_driver_sql(
                "UPDATE jobs SET quota_settled = TRUE WHERE status IN ('succeeded', 'failed')"
            )
            for model in (RedemptionBatch, RedemptionCode, CreditBalance, CreditEntry):
                model.__table__.create(connection, checkfirst=True)
        # 版本13增加渠道展示名；空值由前台目录按稳定渠道顺序显示默认编号。
        if revision is not None and revision < 13:
            columns = {column["name"] for column in inspect(connection).get_columns("channels")}
            if "display_name" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE channels ADD COLUMN display_name VARCHAR(100) NOT NULL DEFAULT ''"
                )
        # 版本14增加独立系统配置及任务模板的长期媒体引用，不变更已有到期时间。
        SystemConfig.__table__.create(connection, checkfirst=True)
        if revision is not None and revision < 14:
            columns = {
                column["name"] for column in inspect(connection).get_columns("prompt_templates")
            }
            for name, definition in {
                "source_job_id": "VARCHAR(36)",
                "result_images": "JSON NOT NULL DEFAULT '[]'",
                "reference_images": "JSON NOT NULL DEFAULT '[]'",
            }.items():
                if name not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE prompt_templates ADD COLUMN {name} {definition}"
                    )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS prompt_templates_source_job_idx "
                "ON prompt_templates (source_job_id)"
            )
        # 版本15增加认证验证码独立开关，旧站点默认保持开启。
        if revision is not None and revision < 15:
            columns = {
                column["name"] for column in inspect(connection).get_columns("system_config")
            }
            for name in ("login_captcha_enabled", "register_captcha_enabled"):
                if name not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE system_config ADD COLUMN {name} BOOLEAN NOT NULL DEFAULT TRUE"
                    )
        if revision is not None and revision != SCHEMA_VERSION:
            connection.execute(
                update(schema_revision)
                .where(schema_revision.c.id == 1)
                .values(version=SCHEMA_VERSION)
            )

        with Session(bind=connection) as db:
            if db.get(SystemConfig, 1) is None:
                db.add(SystemConfig(id=1))
            if revision is None:
                db.add(StudioPolicy(id=1))
            if revision is not None and revision < 7:
                discard_retired_content(db)
            initialize_admin(db, settings)
            seed_sources(db)
            sync_existing_templates(db)
            db.flush()
        if revision is None:
            connection.execute(insert(schema_revision).values(id=1, version=SCHEMA_VERSION))


def main() -> None:
    """解析命令行参数并管理数据库引擎生命周期；执行结束始终释放连接资源。"""
    parser = argparse.ArgumentParser(
        description="Initialize the studio database and administrator."
    )
    parser.parse_args()
    settings = Settings()
    settings.validate_runtime()
    engine = build_engine(settings.database_url, settings.database_type)
    try:
        bootstrap_database(engine, settings)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
