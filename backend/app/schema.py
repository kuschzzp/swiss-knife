import argparse

from sqlalchemy import Column, Integer, MetaData, Table, insert, select, update
from sqlalchemy.orm import Session

from .auth import hash_password, normalize_username
from .db import Base, build_engine
from .models import PromptTemplate, StudioPolicy, User
from .settings import Settings

SCHEMA_VERSION = 3
SCHEMA_LOCK = 828_623_134_625
schema_revision = Table(
    "studio_schema_revision", MetaData(),
    Column("id", Integer, primary_key=True),
    Column("version", Integer, nullable=False),
)
TEMPLATES = [
    (
        "电影感风景", "风景",
        "蓝调时刻的雪山，一座朱红色观测站，远处云海翻涌。广角构图，保留自然光影和丰富的山体纹理。",
        False,
    ),
    (
        "商品白底图", "商品",
        "保留参考图中的产品外形、颜色与细节。把产品放在暖白背景中，采用柔和侧光和简洁的商品摄影构图。",
        True,
    ),
    (
        "插画头像", "插画",
        "绘制一张清新的半身头像插画。浅色背景，柔和色块，自然表情，画面留白充足。",
        False,
    ),
    (
        "建筑摄影", "建筑",
        "拍摄一座傍晚的现代住宅。以自然光突出建筑线条、玻璃和石材纹理，呈现平静的居住氛围。",
        False,
    ),
]


def initialize_admin(db: Session, settings: Settings) -> None:
    username = normalize_username(settings.admin_username)
    username_key = username.casefold()
    existing = db.scalar(select(User).where(User.username_key == username_key))
    if existing is not None:
        if not existing.is_superuser:
            raise RuntimeError("STUDIO_ADMIN_USERNAME belongs to a regular account. Choose the existing admin username.")
        return

    if db.scalar(select(User.id).where(User.is_superuser.is_(True)).limit(1)) is not None:
        raise RuntimeError("STUDIO_ADMIN_USERNAME must match the existing administrator.")

    try:
        password_hash = hash_password(settings.admin_password)
    except ValueError as exc:
        raise RuntimeError("Set STUDIO_ADMIN_PASSWORD to a valid password for the initial administrator.") from exc
    db.add(User(username=username, username_key=username_key, password_hash=password_hash, is_superuser=True))


def bootstrap_database(engine, settings: Settings) -> None:
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK,))
        schema_revision.create(connection, checkfirst=True)
        revision = connection.scalar(select(schema_revision.c.version).where(schema_revision.c.id == 1))
        if revision is None:
            Base.metadata.create_all(connection)
        elif revision not in (1, 2, SCHEMA_VERSION):
            raise RuntimeError(f"Unsupported studio schema revision {revision}; expected {SCHEMA_VERSION}.")
        if revision == 1:
            connection.exec_driver_sql("ALTER TABLE channels ADD COLUMN priority INTEGER NOT NULL DEFAULT 0")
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
            connection.exec_driver_sql("ALTER TABLE jobs ADD COLUMN quality VARCHAR(10) NOT NULL DEFAULT 'auto'")
            connection.exec_driver_sql("ALTER TABLE jobs ADD COLUMN background VARCHAR(12) NOT NULL DEFAULT 'auto'")
            connection.execute(
                update(schema_revision).where(schema_revision.c.id == 1).values(version=SCHEMA_VERSION)
            )

        with Session(bind=connection) as db:
            if revision is None:
                db.add(StudioPolicy(id=1))
                db.add_all(
                    PromptTemplate(
                        name=name, category=category, prompt=prompt, requires_reference=required, order=order
                    )
                    for order, (name, category, prompt, required) in enumerate(TEMPLATES)
                )
            initialize_admin(db, settings)
            db.flush()
        if revision is None:
            connection.execute(insert(schema_revision).values(id=1, version=SCHEMA_VERSION))


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize the studio database and administrator.")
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
