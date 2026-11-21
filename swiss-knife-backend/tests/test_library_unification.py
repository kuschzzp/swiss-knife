"""真实推荐、输入图与示例隔离、管理员模板统一素材目录的接口回归。"""

import json
from io import BytesIO

from PIL import Image
from sqlalchemy import select, text
from support import ADMIN_API, csrf, login_admin, register_member

from app.library.catalog import serialize_item
from app.library.models import CatalogItem, LibrarySource
from app.library.references import REFERENCE_REVISION, prompt_uses_reference
from app.library.subscriptions import parse_document
from app.persistence.models import PromptTemplate, User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database

PUBLIC = "/api/library"
ADMIN = "/api/admin/library"


def test_recommendations_only_include_real_visible_items(client):
    assert client.get(PUBLIC + "/recommendations/").json() == {"items": []}
    with client.app.state.session_factory.begin() as db:
        source = db.scalar(select(LibrarySource))
        source.enabled = False
        rows = [
            CatalogItem(
                id=f"real-{i}",
                title=f"真实素材{i}",
                category="测试",
                prompt="蓝色杯子",
                cover_url="https://example.com/result.png",
                status="published",
            )
            for i in range(15)
        ]
        db.add_all(rows)
        db.add_all(
            [
                CatalogItem(
                    id="hidden", title="隐藏", category="测试", prompt="不能推荐", status="hidden"
                ),
                CatalogItem(
                    id="removed",
                    title="已移除",
                    category="测试",
                    prompt="不能推荐",
                    available=False,
                ),
                CatalogItem(
                    id="disabled-source",
                    title="来源关闭",
                    category="测试",
                    prompt="不能推荐",
                    subscription_id=source.id,
                ),
            ]
        )
    response = client.get(PUBLIC + "/recommendations/")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert len(ids) == len(set(ids)) == 6 and all(value.startswith("real-") for value in ids)
    assert len(client.get(PUBLIC + "/recommendations/?limit=12").json()["items"]) == 12
    assert client.get(PUBLIC + "/recommendations/?limit=99").status_code == 422
    login_admin(client)
    client.put(PUBLIC + f"/items/{ids[0]}/favorite/", headers=csrf(client))
    assert next(
        item
        for item in client.get(PUBLIC + "/items/?favorites=true").json()["items"]
        if item["id"] == ids[0]
    )["favorite"]


def test_example_images_do_not_imply_reference_inputs():
    def parse(prompt, mode=""):
        return parse_document(
            json.dumps(
                [
                    {
                        "id": "test",
                        "title": "案例",
                        "prompt": prompt,
                        "coverUrl": "https://example.com/result.png",
                        "referenceImageUrls": [
                            "https://example.com/result.png",
                            "https://example.com/input.png",
                        ],
                        "imageMode": mode,
                    }
                ]
            ).encode(),
            "source",
            "测试",
            "",
        )[0]

    text = parse("电影感的雨夜街道，暖色灯光")
    assert not text["requires_reference"] and text["reference_images"] == []
    assert text["images"][0]["role"] == "result"
    image = parse("根据上传的照片，保留人物面部特征，更换场景")
    assert image["requires_reference"]
    assert [item["url"] for item in image["reference_images"]] == ["https://example.com/input.png"]
    assert parse("将主体放到海边", "edit")["requires_reference"]
    assert image["source_revision"].startswith(REFERENCE_REVISION)
    assert prompt_uses_reference("Use the attached photo and preserve the face")


def test_old_wrong_reference_flags_and_covers_are_filtered_on_read_and_download(
    client, monkeypatch
):
    login_admin(client)
    with client.app.state.session_factory.begin() as db:
        source = db.scalar(select(LibrarySource))
        row = CatalogItem(
            id="old-record",
            title="旧素材",
            category="测试",
            prompt="电影感的城市夜景",
            subscription_id=source.id,
            requires_reference=True,
            cover_url="https://example.com/result.png",
            images=[{"url": "https://example.com/result.png", "role": "result"}],
            reference_images=[{"url": "https://example.com/result.png", "role": "reference"}],
            source_revision="old-hash",
        )
        db.add(row)
    response = client.get(PUBLIC + "/items/old-record/").json()
    assert response["reference_images"] == [] and not response["requires_reference"]

    def forbidden(*args):
        raise AssertionError("a result image must never be downloaded as an original reference")

    monkeypatch.setattr("app.library.media._download_image", forbidden)
    assert (
        client.post(PUBLIC + "/items/old-record/references/0/", headers=csrf(client)).status_code
        == 404
    )
    with client.app.state.session_factory.begin() as db:
        row = db.get(CatalogItem, "old-record")
        row.prompt = "使用参考图中的人物，保留身份"
        assert serialize_item(row)["requires_reference"]
        assert serialize_item(row)["reference_images"] == []


def test_manual_templates_share_catalog_favorites_visibility_and_lifecycle(client):
    login_admin(client)
    body = {
        "name": "管理员真实模板",
        "category": "摄影",
        "prompt": "在{{场景}}拍摄一只猫",
        "requires_reference": True,
    }
    created = client.post(ADMIN_API + "/templates/", json=body, headers=csrf(client))
    assert created.status_code == 201, created.text
    identifier = created.json()["id"]
    item_id = f"admin-template:{identifier}"
    detail = PUBLIC + f"/items/{item_id}/"
    admin_detail = ADMIN + f"/items/{item_id}/"
    row = client.get(detail).json()
    assert row["prompt"] == body["prompt"] and row["fields"][0]["key"] == "场景"
    assert row["reference_images"] == []
    assert client.put(detail + "favorite/", headers=csrf(client)).status_code == 200
    output = BytesIO()
    Image.new("RGB", (12, 8), "blue").save(output, "PNG")
    uploaded = client.post(
        ADMIN_API + f"/templates/{identifier}/example/",
        files={"image": ("cat.png", output.getvalue(), "image/png")},
        headers=csrf(client),
    )
    assert uploaded.status_code == 200
    row = client.get(detail).json()
    assert row["cover_url"] == row["images"][0]["url"] and row["images"][0]["role"] == "result"
    assert row["reference_images"] == []
    assert (
        client.put(admin_detail, json={"status": "hidden"}, headers=csrf(client)).status_code == 200
    )
    assert client.get(detail).status_code == 404
    assert all(
        item["id"] != item_id for item in client.get(PUBLIC + "/recommendations/").json()["items"]
    )
    # 隐藏不会被模板编辑或再次启动覆盖。
    assert (
        client.put(
            ADMIN_API + f"/templates/{identifier}/",
            json={**body, "prompt": "猫在窗边"},
            headers=csrf(client),
        ).status_code
        == 200
    )
    bootstrap_database(client.app.state.session_factory.kw["bind"], client.app.state.settings)
    assert client.get(admin_detail).json()["status"] == "hidden"
    url = row["cover_url"]
    register_member(client, "template-viewer", "template-viewer-password")
    assert client.get(url).status_code == 404
    assert client.get("/api/templates/").json() == []
    login_admin(client)
    assert (
        client.put(
            admin_detail,
            json={"status": "published", "prompt": "猫在花园里", "fields": []},
            headers=csrf(client),
        ).status_code
        == 200
    )
    with client.app.state.session_factory() as db:
        assert db.get(PromptTemplate, identifier).prompt == "猫在花园里"
    assert (
        client.delete(ADMIN_API + f"/templates/{identifier}/", headers=csrf(client)).status_code
        == 204
    )
    assert client.get(admin_detail).status_code == 404
    assert client.get(PUBLIC + "/items/?favorites=true").json()["total"] == 0


def test_upgrade_adds_avatar_and_merges_existing_templates_once(client):
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    with factory.begin() as db:
        owner = db.scalar(select(User).where(User.is_superuser.is_(True)))
        previous = (owner.id, owner.password_hash)
        db.add(PromptTemplate(name="升级前模板", category="摄影", prompt="海边"))
    with engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE users DROP COLUMN avatar_image")
        connection.execute(text("UPDATE studio_schema_revision SET version=7 WHERE id=1"))
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        owner = db.get(User, previous[0])
        assert owner.password_hash == previous[1] and owner.avatar_image == ""
        assert (
            db.scalar(text("SELECT version FROM studio_schema_revision WHERE id=1"))
            == SCHEMA_VERSION
        )
        assert len(list(db.scalars(select(CatalogItem)))) == 1
