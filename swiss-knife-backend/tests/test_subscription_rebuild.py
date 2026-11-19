"""验证一次性重建确实清除旧公共素材/协议，且不会在后续启动重复清空新订阅。"""

from sqlalchemy import insert, select, update

from app.library.models import CatalogFavorite, CatalogItem, LibrarySource, PersonalAsset
from app.persistence.models import Channel, ImageModel, PromptTemplate, User
from app.persistence.schema import bootstrap_database, schema_revision


def test_previous_catalog_and_protocols_are_discarded_once(client):
    factory = client.app.state.session_factory
    with factory.begin() as db:
        admin = db.scalar(select(User).where(User.is_superuser.is_(True)))
        db.add(PersonalAsset(user_id=admin.id, name="私人素材", size_bytes=16))
        db.add(PromptTemplate(name="旧模板", category="测试", prompt="旧提示词"))
        old = Channel(name="已移除协议", protocol="retired", base_url="https://example.com")
        db.add(old)
        db.flush()
        db.add(ImageModel(channel_id=old.id, name="旧模型", upstream_model="retired-model"))
        db.add(CatalogItem(id="old-catalog", title="旧案例", category="测试", prompt="旧正文"))
        db.flush()
        db.add(CatalogFavorite(user_id=admin.id, item_id="old-catalog"))
        db.execute(update(schema_revision).values(version=6))

    engine = factory.kw["bind"]
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        assert db.scalar(select(CatalogItem.id)) is None
        assert db.scalar(select(CatalogFavorite.item_id)) is None
        assert db.scalar(select(PromptTemplate.id)) is None
        assert db.scalar(select(Channel.id).where(Channel.protocol == "retired")) is None
        assert db.scalar(select(ImageModel.id)) is None
        assert db.scalar(select(PersonalAsset.name)) == "私人素材"
        assert len(list(db.scalars(select(LibrarySource.id)))) == 7

    # 写入新版素材后再次启动，不再触发一次性删除。
    with factory.begin() as db:
        db.execute(
            insert(CatalogItem).values(
                id="new-catalog", title="新案例", category="测试", prompt="新正文"
            )
        )
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        assert db.get(CatalogItem, "new-catalog") is not None
