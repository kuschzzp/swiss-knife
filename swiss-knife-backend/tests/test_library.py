import uuid
from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from support import ADMIN_API, create_channel, csrf, login_admin, register_member

from app.generation.execution import clean_storage
from app.library.catalog import upsert_catalog_records
from app.library.models import LIBRARY_TABLES, PersonalAsset
from app.persistence.database import utc_now
from app.persistence.models import PromptTemplate, StudioPolicy, User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database

PUBLIC = "/api/library"
ADMIN = "/api/admin/library"


def record(identifier="test-library-item", **changes):
    return {
        "id": identifier,
        "title": "可填写的人像",
        "category": "人像",
        "prompt": "在{{scene}}拍摄人像",
        "description": "自有测试模板",
        "tags": ["柔光", "测试独有色彩"],
        "fields": [{"key": "scene", "label": "场景", "default": "海边"}],
        "source_name": "测试来源",
        "source_url": "https://example.com/source",
        "license": "test-only",
        "status": "published",
        **changes,
    }


def publish(db, **changes):
    upsert_catalog_records(db, [record(**changes)])
    db.commit()


def png():
    output = BytesIO()
    Image.new("RGB", (12, 8), "blue").save(output, "PNG")
    return output.getvalue()


def upload(client, **changes):
    return client.post(
        PUBLIC + "/assets/",
        data={"name": "我的人物", "kind": "person", **changes},
        files={"image": ("../../subject.png", png(), "image/png")},
        headers=csrf(client),
    )


def register(client, username):
    result = register_member(client, username, "test-person-password")
    assert result.status_code == 201, result.text


def recipe_body(asset_id=None, **changes):
    return {
        "name": "海边人像",
        "prompt": "在海边拍摄人像",
        "options": {
            "model": "1",
            "size": "1024x1024",
            "count": 1,
            "quality": "auto",
            "background": "auto",
        },
        "reference_asset_id": asset_id,
        "template_id": "test-library-item",
        "values": {"scene": "海边"},
        **changes,
    }


def test_catalog_visibility_pagination_search_favorites_and_auth(client):
    assert client.get(PUBLIC + "/items/").status_code == 401
    login_admin(client)
    with client.app.state.session_factory() as db:
        publish(db)
        upsert_catalog_records(db, [record("hidden-item", title="未公开", status="draft")])
        db.commit()
    results = client.get(PUBLIC + "/items/", params={"q": "测试独有色彩"}).json()
    assert results["total"] == 1 and results["page_size"] == 24
    assert results["items"][0]["id"] == "test-library-item"
    assert results["facets"]["categories"] == [{"name": "人像", "count": 1}]
    assert client.get(PUBLIC + "/items/hidden-item/").status_code == 404
    path = PUBLIC + "/items/test-library-item/favorite/"
    assert client.put(path).status_code == 403
    for _ in range(2):
        assert client.put(path, headers=csrf(client)).json() == {"favorite": True}
    assert client.get(PUBLIC + "/items/", params={"favorites": True}).json()["total"] == 1
    register(client, "library-user")
    assert client.get(PUBLIC + "/items/", params={"favorites": True}).json()["total"] == 0
    assert client.get(ADMIN + "/items/").status_code == 403
    login_admin(client)
    assert (
        client.get(ADMIN + "/items/", params={"status": "draft", "q": "未公开"}).json()["total"]
        == 1
    )
    assert client.delete(path, headers=csrf(client)).json() == {"favorite": False}
    assert client.delete(path, headers=csrf(client)).json() == {"favorite": False}


def test_admin_import_is_reviewed_and_seed_insert_only_does_not_overwrite_edits(client):
    login_admin(client)
    payload = {"source": "banana", "records": [record()]}
    assert client.post(ADMIN + "/import/", json=payload).status_code == 403
    imported = client.post(ADMIN + "/import/", json=payload, headers=csrf(client))
    assert imported.status_code == 200, imported.text
    assert imported.json()["inserted"] == 1
    assert client.get(PUBLIC + "/items/test-library-item/").status_code == 404
    item_path = ADMIN + "/items/test-library-item/"
    published = client.put(
        item_path, json={"status": "published", "title": "管理员改名"}, headers=csrf(client)
    )
    assert published.status_code == 200, published.text
    assert published.json()["source_url"] == "https://example.com/source"
    with client.app.state.session_factory() as db:
        result = upsert_catalog_records(db, [record()], insert_only=True)
        db.commit()
        assert result["skipped"] == 1
    assert client.get(PUBLIC + "/items/test-library-item/").json()["title"] == "管理员改名"
    before = client.get(item_path).json()
    assert (
        client.put(
            item_path, json={"prompt": "缺少字段{{missing}}"}, headers=csrf(client)
        ).status_code
        == 422
    )
    assert client.get(item_path).json() == before
    invalid = {
        "source": "banana",
        "records": [
            record("batch-first"),
            record("batch-second", source_url="javascript:alert(1)"),
        ],
    }
    assert client.post(ADMIN + "/import/", json=invalid, headers=csrf(client)).status_code == 422
    assert client.get(ADMIN + "/items/batch-first/").status_code == 404


def test_owner_only_assets_normalized_and_survive_job_retention(client, monkeypatch):
    register(client, "asset-owner")
    created = upload(client)
    assert created.status_code == 201, created.text
    asset = created.json()
    data = client.get(asset["url"])
    assert data.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(data.content)) as image:
        assert image.size == (12, 8) and not image.getexif()
    assert client.get(PUBLIC + "/assets/").json()["usage"]["count"] == 1
    root = client.app.state.settings.media_root
    assert len(list((root / "library").rglob("*.webp"))) == 1
    assert not list(root.rglob("subject.png"))
    created_recipe = client.post(
        PUBLIC + "/recipes/", json=recipe_body(asset["id"]), headers=csrf(client)
    )
    assert created_recipe.status_code == 201, created_recipe.text
    recipe_id = created_recipe.json()["id"]
    monkeypatch.setattr("app.generation.execution.utc_now", lambda: utc_now() + timedelta(days=8))
    clean_storage(client.app.state.session_factory, client.app.state.settings)
    assert client.get(asset["url"]).status_code == 200
    assert client.get(PUBLIC + "/recipes/" + recipe_id + "/").status_code == 200
    login_admin(client)
    assert client.get(asset["url"]).status_code == 404
    assert client.get(PUBLIC + "/assets/").json()["items"] == []
    assert (
        client.delete(PUBLIC + "/assets/" + asset["id"] + "/", headers=csrf(client)).status_code
        == 404
    )
    assert client.get(PUBLIC + "/recipes/" + recipe_id + "/").status_code == 404
    assert (
        client.post(
            PUBLIC + "/recipes/", json=recipe_body(asset["id"]), headers=csrf(client)
        ).status_code
        == 404
    )


def test_recipe_missing_asset_is_explicit_and_prompt_only_reference_requirement_is_preserved(
    client,
):
    login_admin(client)
    asset = upload(client).json()
    recipe = client.post(
        PUBLIC + "/recipes/", json=recipe_body(asset["id"]), headers=csrf(client)
    ).json()
    assert recipe["requires_reference"] and not recipe["reference_missing"]
    assert recipe["reference_asset"]["id"] == asset["id"]
    assert (
        client.delete(PUBLIC + "/assets/" + asset["id"] + "/", headers=csrf(client)).status_code
        == 204
    )
    restored = client.get(PUBLIC + "/recipes/" + recipe["id"] + "/").json()
    assert restored["reference_missing"] and restored["reference_asset"] is None
    assert restored["requires_reference"] and restored["prompt"] == recipe["prompt"]
    prompt_only = client.post(
        PUBLIC + "/recipes/", json=recipe_body(requires_reference=True), headers=csrf(client)
    ).json()
    assert prompt_only["requires_reference"] and not prompt_only["reference_missing"]
    assert (
        client.delete(PUBLIC + "/recipes/" + recipe["id"] + "/", headers=csrf(client)).status_code
        == 204
    )
    assert client.get(PUBLIC + "/recipes/" + recipe["id"] + "/").status_code == 404


def test_asset_quotas_invalid_files_and_recipe_limits(client, monkeypatch):
    login_admin(client)
    bad = client.post(
        PUBLIC + "/assets/",
        data={"name": "bad", "kind": "pose"},
        files={"image": ("bad.png", b"invalid", "image/png")},
        headers=csrf(client),
    )
    assert bad.status_code == 400
    assert upload(client, name="   ").status_code == 422
    monkeypatch.setattr("app.library.assets.MAX_ASSETS", 1)
    assert upload(client).status_code == 201
    assert upload(client).status_code == 409
    monkeypatch.setattr("app.library.assets.MAX_ASSETS", 100)
    monkeypatch.setattr("app.library.assets.MAX_STORAGE_BYTES", 1)
    assert upload(client).status_code == 409
    monkeypatch.setattr("app.library.recipes.MAX_RECIPES", 1)
    assert (
        client.post(PUBLIC + "/recipes/", json=recipe_body(), headers=csrf(client)).status_code
        == 201
    )
    assert (
        client.post(PUBLIC + "/recipes/", json=recipe_body(), headers=csrf(client)).status_code
        == 409
    )


def test_upload_rolls_back_file_when_database_commit_fails(client, monkeypatch):
    login_admin(client)

    def fail_commit(_):
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        upload(client)
    assert not list(client.app.state.settings.media_root.rglob("*.webp"))
    with client.app.state.session_factory() as db:
        assert not list(db.scalars(select(PersonalAsset)))


def test_revision_three_upgrade_adds_library_without_resetting_existing_data(client):
    login_admin(client)
    channel = create_channel(client)
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    with factory() as db:
        before_templates = [
            (row.id, row.prompt)
            for row in db.scalars(select(PromptTemplate).order_by(PromptTemplate.id))
        ]
        policy = db.get(StudioPolicy, 1)
        policy.daily_user_limit = 37
        db.commit()
    with engine.begin() as connection:
        for table in reversed(LIBRARY_TABLES):
            table.drop(connection)
        connection.execute(text("UPDATE studio_schema_revision SET version=3 WHERE id=1"))
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        assert (
            db.scalar(text("SELECT version FROM studio_schema_revision WHERE id=1"))
            == SCHEMA_VERSION
            == 6
        )
        assert db.get(StudioPolicy, 1).daily_user_limit == 37
        assert [
            (row.id, row.prompt)
            for row in db.scalars(select(PromptTemplate).order_by(PromptTemplate.id))
        ] == before_templates
        assert db.scalar(select(User.username).where(User.is_superuser.is_(True))) == "studio-admin"
    assert client.get(ADMIN_API + "/channels/").json()[0]["id"] == channel["id"]
    assert client.get(PUBLIC + "/items/").status_code == 200


@pytest.mark.parametrize(
    "change",
    [
        {"prompt": "x" * 20001},
        {"options": {"model": "1", "size": "1024x1024", "count": 11}},
        {"values": {"bad key": "x"}},
        {"reference_asset_id": str(uuid.uuid4())},
    ],
)
def test_recipe_rejects_invalid_or_foreign_reference(client, change):
    login_admin(client)
    result = client.post(PUBLIC + "/recipes/", json=recipe_body(**change), headers=csrf(client))
    assert result.status_code == (404 if "reference_asset_id" in change else 422)


def test_catalog_keyword_search_preserves_literal_percent_underscore_and_backslash(client):
    """相近正文不能因 LIKE 通配符含义混入用户的精确字符搜索。"""
    login_admin(client)
    with client.app.state.session_factory() as db:
        upsert_catalog_records(
            db,
            [
                record("literal-search", title=r"marker100%_A\B-tail", tags=[]),
                record("wildcard-lookalike", title="marker100-many-AB-tail", tags=[]),
            ],
        )
        db.commit()
    for query in [r"marker100%_A\B", r"A\B-tail"]:
        result = client.get(PUBLIC + "/items/", params={"q": query}).json()
        assert [row["id"] for row in result["items"]] == ["literal-search"]
        assert result["total"] == 1
