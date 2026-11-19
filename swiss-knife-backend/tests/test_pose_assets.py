"""私人姿势与多图配方的HTTP契约、所有权、失败补偿与数据库升级回归。"""

import json
from io import BytesIO
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session
from support import csrf, login_admin, register_member

from app.library.models import CreativeRecipe, PersonalAsset
from app.library.poses import JOINTS
from app.persistence.models import User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database


def png(color="blue"):
    output = BytesIO()
    Image.new("RGB", (24, 32), color).save(output, "PNG")
    return output.getvalue()


def pose(**changes):
    return {
        "version": 1,
        "presetId": "standing",
        "name": "站姿",
        "rotations": {joint: {"x": 0, "y": 0, "z": 0} for joint in JOINTS},
        "height": 0.94,
        "yaw": 0,
        "bodyScale": 1,
        "background": "paper",
        "skeleton": False,
        "grid": True,
        "prop": "none",
        "ratio": "portrait",
        "camera": {"position": [2.6, 1.7, 4], "target": [0, 0.95, 0], "zoom": 1},
        **changes,
    }


def upload(client, document=None, kind="pose"):
    data = {"name": "保存的姿势", "kind": kind}
    if document is not None:
        data["pose_document"] = json.dumps(document)
    return client.post(
        "/api/library/assets/",
        data=data,
        files={"image": ("pose.png", png(), "image/png")},
        headers=csrf(client),
    )


def recipe(ids=None, descriptions=None, **changes):
    return {
        "name": "多图姿势配方",
        "prompt": "组合人物和姿势",
        "options": {
            "model": "gpt-image-2",
            "size": "1024x1024",
            "count": 1,
        },
        "reference_asset_ids": ids or [],
        "reference_descriptions": descriptions or [],
        **changes,
    }


def test_pose_roundtrip_update_replaces_preview_and_retains_owner_only(client):
    login_admin(client)
    document = pose()
    result = upload(client, document)
    assert result.status_code == 201, result.text
    asset = result.json()
    assert asset["pose_document"] == document
    old_image = client.get(asset["url"]).content
    assert client.get("/api/library/assets/").json()["items"][0]["pose_document"] == document
    updated_document = pose(name="转身", yaw=45)
    url = f"/api/library/assets/{asset['id']}/"
    assert client.patch(url, data={"name": "被拒绝"}).status_code == 403
    changed = client.patch(
        url,
        data={"name": "转身姿势", "pose_document": json.dumps(updated_document)},
        files={"image": ("new.png", png("red"), "image/png")},
        headers=csrf(client),
    )
    assert changed.status_code == 200, changed.text
    new_asset = changed.json()
    assert new_asset["pose_document"] == updated_document and new_asset["name"] == "转身姿势"
    assert "?v=" in new_asset["url"]
    assert client.get(new_asset["url"]).content != old_image
    assert len(list(client.app.state.settings.media_root.glob("library/*/*.webp"))) == 1
    assert register_member(client, "other-pose-owner").status_code == 201
    assert client.patch(url, data={"name": "偷改"}, headers=csrf(client)).status_code == 404
    assert client.get(new_asset["url"]).status_code == 404
    assert client.get("/api/library/assets/").json()["items"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"version": 2},
        {"yaw": float("nan")},
        {"bodyScale": 9},
        {"rotations": {}},
        {"skeleton": "true"},
        {"camera": {"position": [0, 0, 0], "target": [0, 0, 0], "zoom": float("inf")}},
        {"script": "https://untrusted.example/pose"},
    ],
)
def test_invalid_pose_document_is_rejected_without_files(client, changes):
    login_admin(client)
    response = upload(client, pose(**changes))
    assert response.status_code == 422
    assert not list(client.app.state.settings.media_root.glob("library/*/*.webp"))


def test_nonpose_document_rejected_and_old_pose_png_remains_usable(client):
    login_admin(client)
    assert upload(client, pose(), kind="person").status_code == 422
    legacy = upload(client).json()
    assert legacy["pose_document"] is None
    assert client.get(legacy["url"]).status_code == 200
    renamed = client.patch(
        f"/api/library/assets/{legacy['id']}/", data={"name": "旧PNG"}, headers=csrf(client)
    )
    assert renamed.status_code == 200 and renamed.json()["pose_document"] is None


def test_failed_pose_update_keeps_old_document_and_preview(client, monkeypatch):
    login_admin(client)
    asset = upload(client, pose()).json()
    before = client.get(asset["url"]).content

    def failed_commit(_):
        raise RuntimeError("database rejected")

    with monkeypatch.context() as patched:
        patched.setattr(Session, "commit", failed_commit)
        with pytest.raises(RuntimeError, match="database rejected"):
            client.patch(
                f"/api/library/assets/{asset['id']}/",
                data={"pose_document": json.dumps(pose(yaw=40))},
                files={"image": ("new.png", png("red"), "image/png")},
                headers=csrf(client),
            )
    saved = client.get("/api/library/assets/").json()["items"][0]
    assert saved["pose_document"]["yaw"] == 0
    assert client.get(saved["url"]).content == before
    assert len(list(client.app.state.settings.media_root.glob("library/*/*.webp"))) == 1


def test_ordered_recipe_images_descriptions_missing_slots_and_legacy_compatibility(client):
    login_admin(client)
    first, second = upload(client).json(), upload(client, pose()).json()
    ids = [second["id"], first["id"]]
    descriptions = ["转身的姿势", ""]
    result = client.post(
        "/api/library/recipes/", json=recipe(ids, descriptions), headers=csrf(client)
    )
    assert result.status_code == 201, result.text
    saved = result.json()
    assert saved["reference_asset_ids"] == ids
    assert [asset["id"] for asset in saved["reference_assets"]] == ids
    assert saved["reference_descriptions"] == descriptions
    assert saved["reference_asset_id"] == ids[0] and saved["requires_reference"]
    assert (
        client.delete(f"/api/library/assets/{second['id']}/", headers=csrf(client)).status_code
        == 204
    )
    missing = client.get(f"/api/library/recipes/{saved['id']}/").json()
    assert missing["reference_assets"][0] is None
    assert missing["reference_assets"][1]["id"] == first["id"]
    assert missing["reference_missing_count"] == 1 and missing["reference_missing"]
    old_body = recipe()
    old_body.pop("reference_asset_ids")
    old_body["reference_asset_id"] = first["id"]
    old = client.post("/api/library/recipes/", json=old_body, headers=csrf(client))
    assert old.status_code == 201 and old.json()["reference_asset_ids"] == [first["id"]]
    bad = client.post(
        "/api/library/recipes/", json=recipe([first["id"]], ["a", "b"]), headers=csrf(client)
    )
    assert bad.status_code == 422
    register_member(client, "other-recipe-owner")
    assert (
        client.post(
            "/api/library/recipes/", json=recipe([first["id"]]), headers=csrf(client)
        ).status_code
        == 404
    )
    assert client.get(f"/api/library/recipes/{saved['id']}/").status_code == 404


def test_schema_five_upgrade_adds_columns_and_preserves_old_assets_and_recipe(client):
    login_admin(client)
    asset = upload(client).json()
    legacy_body = recipe()
    legacy_body.pop("reference_asset_ids")
    legacy_body["reference_asset_id"] = asset["id"]
    saved = client.post("/api/library/recipes/", json=legacy_body, headers=csrf(client)).json()
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    with engine.begin() as connection:
        for table, columns in {
            "jobs": ["reference_images"],
            "library_personal_assets": ["pose_document", "image_revision"],
            "library_recipes": [
                "reference_asset_ids",
                "reference_descriptions",
                "required_reference_count",
            ],
        }.items():
            for column in columns:
                connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN {column}")
        connection.execute(text("UPDATE studio_schema_revision SET version=5 WHERE id=1"))
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        assert db.scalar(text("SELECT version FROM studio_schema_revision")) == SCHEMA_VERSION
        assert db.scalar(select(User.id)) is not None
        assert db.get(PersonalAsset, UUID(asset["id"])).pose_document is None
        assert db.get(CreativeRecipe, UUID(saved["id"])).reference_asset_ids == []
        assert "reference_images" in {
            column["name"] for column in inspect(db.connection()).get_columns("jobs")
        }
    migrated = client.get(f"/api/library/recipes/{saved['id']}/").json()
    assert migrated["reference_asset_ids"] == [asset["id"]]
    assert client.get(asset["url"]).status_code == 200


def test_recipe_without_images_preserves_expected_slots_and_pose_descriptions(client):
    login_admin(client)
    body = recipe(required_reference_count=3, requires_reference=True)
    body["reference_descriptions"] = ["", "侧身姿势", ""]
    saved = client.post("/api/library/recipes/", json=body, headers=csrf(client))
    assert saved.status_code == 201, saved.text
    response = saved.json()
    assert response["reference_asset_ids"] == [] and response["reference_assets"] == []
    assert response["required_reference_count"] == 3 and response["reference_missing_count"] == 3
    assert response["reference_descriptions"] == ["", "侧身姿势", ""]
    assert response["prompt"] == body["prompt"]
    body["required_reference_count"] = 0
    assert client.post("/api/library/recipes/", json=body, headers=csrf(client)).status_code == 422
