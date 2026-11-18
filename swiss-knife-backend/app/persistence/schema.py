"""数据库版本迁移、初始管理员与幂等种子数据初始化。

迁移与引导数据位于同一事务，PostgreSQL 使用 advisory lock 串行化多个 Web /
Worker 的同时启动；未知版本立即拒绝启动，防止旧程序误操作较新数据库。"""

import argparse

from sqlalchemy import Column, Integer, MetaData, Table, insert, inspect, select, update
from sqlalchemy.orm import Session

from app.auth.challenges import CaptchaChallenge
from app.auth.passwords import hash_password, normalize_username
from app.core.settings import Settings
from app.library.catalog import seed_catalog
from app.library.models import LIBRARY_TABLES
from app.persistence.database import Base, build_engine
from app.persistence.models import PromptTemplate, StudioPolicy, User

SCHEMA_VERSION = 6
SCHEMA_LOCK = 828_623_134_625
schema_revision = Table(
    "studio_schema_revision",
    MetaData(),
    Column("id", Integer, primary_key=True),
    Column("version", Integer, nullable=False),
)
TEMPLATES = [
    (
        "电影感风景",
        "风景",
        "蓝调时刻的雪山，一座朱红色观测站，远处云海翻涌。广角构图，保留自然光影和丰富的山体纹理。",
        False,
    ),
    (
        "商品白底图",
        "商品",
        "保留参考图中的产品外形、颜色与细节。把产品放在暖白背景中，采用柔和侧光和简洁的商品摄影构图。",
        True,
    ),
    (
        "插画头像",
        "插画",
        "绘制一张清新的半身头像插画。浅色背景，柔和色块，自然表情，画面留白充足。",
        False,
    ),
    (
        "建筑摄影",
        "建筑",
        "拍摄一座傍晚的现代住宅。以自然光突出建筑线条、玻璃和石材纹理，呈现平静的居住氛围。",
        False,
    ),
]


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
        elif revision not in (1, 2, 3, 4, 5, SCHEMA_VERSION):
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

        # 版本 4 只新增独立素材表；不改写已有任务、渠道、配额与旧模板数据。
        for table in LIBRARY_TABLES:
            table.create(connection, checkfirst=True)
        # 版本5只增加短期注册验证码表，不改变旧用户、任务及素材结构。
        CaptchaChallenge.__table__.create(connection, checkfirst=True)
        # 版本6扩展有序参考图、可编辑姿势与多图配方；旧单图字段继续兼容读取。
        if revision is not None and revision < 6:
            additions = {
                "jobs": [("reference_images", "JSON NOT NULL DEFAULT '[]'")],
                "library_personal_assets": [
                    ("pose_document", "JSON"),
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
        if revision is not None and revision != SCHEMA_VERSION:
            connection.execute(
                update(schema_revision)
                .where(schema_revision.c.id == 1)
                .values(version=SCHEMA_VERSION)
            )

        with Session(bind=connection) as db:
            if revision is None:
                db.add(StudioPolicy(id=1))
                db.add_all(
                    PromptTemplate(
                        name=name,
                        category=category,
                        prompt=prompt,
                        requires_reference=required,
                        order=order,
                    )
                    for order, (name, category, prompt, required) in enumerate(TEMPLATES)
                )
            initialize_admin(db, settings)
            seed_catalog(db)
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
    engine = build_engine(settings.database_url)
    try:
        bootstrap_database(engine, settings)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
