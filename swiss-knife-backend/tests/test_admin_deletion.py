"""渠道与模型删除回归：本地配置联动清理、活动任务保护及历史图片保留。"""

from io import BytesIO
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy import select
from support import (
    ADMIN_API,
    CHANNEL_DATA,
    configure_routes,
    create_channel,
    csrf,
    login_admin,
    model_payload,
    register_member,
    submit,
)

from app.generation.execution import process_next_job
from app.media.files import asset_path
from app.persistence.database import utc_now
from app.persistence.models import Channel, ImageModel, Job
from app.providers import GeneratedImage


def create_model(client, channel_id, name="test-image", **overrides):
    response = client.post(
        f"{ADMIN_API}/models/",
        headers=csrf(client),
        json=model_payload(channel_id, name, **overrides),
    )
    assert response.status_code == 201, response.text
    return response.json()


def delete(client, kind, record_id):
    return client.delete(f"{ADMIN_API}/{kind}/{record_id}/", headers=csrf(client))


def test_channel_delete_removes_models_and_key_but_keeps_history_and_images(client, monkeypatch):
    login_admin(client)
    channel = create_channel(client)
    model = create_model(client, channel["id"], is_default=True)
    create_model(client, channel["id"], "disabled-image", enabled=False)
    other = client.post(
        f"{ADMIN_API}/channels/",
        headers=csrf(client),
        json={**CHANNEL_DATA, "name": "保留渠道", "api_key": "other-private-key"},
    ).json()
    other_model = create_model(client, other["id"], "kept-image")
    result, _ = submit(client, model["id"])
    output = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(output, "PNG")
    monkeypatch.setattr(
        "app.generation.execution.generate_images",
        lambda *_args, **_kwargs: [GeneratedImage(output.getvalue(), "image/png", "png")],
    )
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    record = client.get(f"/api/jobs/{result['id']}/").json()
    with factory() as db:
        job = db.get(Job, UUID(result["id"]))
        path = asset_path(settings.media_root, job.images[0])
        assert path.is_file() and db.get(Channel, channel["id"]).api_key_ciphertext
    assert delete(client, "channels", channel["id"]).status_code == 204
    with factory() as db:
        assert db.get(Channel, channel["id"]) is None
        assert (
            list(db.scalars(select(ImageModel).where(ImageModel.channel_id == channel["id"]))) == []
        )
        assert db.get(ImageModel, other_model["id"]) is not None
        history = db.get(Job, UUID(result["id"]))
        assert history.channel_id is None and history.channel_name == channel["name"]
        assert history.status == "succeeded" and history.model_name == model["name"]
    assert path.is_file()
    assert client.get(record["images"][0]["url"]).content == output.getvalue()
    assert client.get(f"/api/jobs/{result['id']}/").status_code == 200
    assert delete(client, "channels", channel["id"]).status_code == 404


@pytest.mark.parametrize("state", ["queued", "running"])
def test_channel_with_active_tasks_cannot_delete_any_configuration(client, state):
    login_admin(client)
    channel = create_channel(client)
    model = create_model(client, channel["id"], is_default=True)
    result, _ = submit(client, model["id"])
    with client.app.state.session_factory.begin() as db:
        task = db.get(Job, UUID(result["id"]))
        task.status = state
        task.started_at = utc_now() if state == "running" else None
    response = delete(client, "channels", channel["id"])
    assert response.status_code == 409 and "任务" in response.json()["error"]
    with client.app.state.session_factory() as db:
        assert db.get(Channel, channel["id"]).api_key_ciphertext
        assert db.get(ImageModel, model["id"]).is_default
        assert db.get(Job, UUID(result["id"])).channel_id == channel["id"]


def test_model_delete_protects_actual_routed_channel_not_input_model_id(client):
    """同名模型跨渠道路由后，保护实际执行配置，不误拦截另外两条渠道的同名模型。"""
    login_admin(client)
    routes = configure_routes(client, client.app.state.settings)
    result, _ = submit(client, routes[0][1])
    with client.app.state.session_factory() as db:
        task = db.get(Job, UUID(result["id"]))
        assert task.channel_id == routes[2][0] and task.model_id == routes[0][1]
    assert delete(client, "models", routes[0][1]).status_code == 204
    assert delete(client, "models", routes[1][1]).status_code == 204
    assert delete(client, "models", routes[2][1]).status_code == 409
    with client.app.state.session_factory.begin() as db:
        task = db.get(Job, UUID(result["id"]))
        task.status, task.finished_at = "failed", utc_now()
    assert delete(client, "models", routes[2][1]).status_code == 204
    history = client.get(f"/api/jobs/{result['id']}/").json()
    assert history["model_name"] == "Common image" and history["status"] == "failed"


def test_discovery_after_delete_does_not_recreate_unselected_remote_model(client, monkeypatch):
    login_admin(client)
    channel = create_channel(client)
    removed = create_model(client, channel["id"], "removed-image")
    kept = create_model(client, channel["id"], "kept-image", is_default=True)
    assert delete(client, "models", removed["id"]).status_code == 204
    monkeypatch.setattr(
        "app.admin.services.channels.discover_catalog",
        lambda *_args: {
            "models": [
                {"upstream_model": name, "image_candidate": True}
                for name in ["removed-image", "kept-image"]
            ],
            "source": "remote",
            "notice": "测试目录",
        },
    )
    discovered = client.post(
        f"{ADMIN_API}/channels/{channel['id']}/discover/",
        headers=csrf(client),
        json={},
    )
    assert discovered.status_code == 200
    advertised = next(
        row for row in discovered.json()["models"] if row["upstream_model"] == "removed-image"
    )
    assert not advertised["configured"] and not advertised["enabled"]
    assert "id" not in advertised
    response = client.put(
        f"{ADMIN_API}/channels/{channel['id']}/models/",
        headers=csrf(client),
        json={
            "models": [
                {key: value for key, value in kept.items() if key not in {"id", "channel_id"}}
            ]
        },
    )
    assert response.status_code == 200
    assert [row["upstream_model"] for row in response.json()["models"]] == ["kept-image"]


def test_configuration_deletion_requires_superuser_and_csrf(client):
    login_admin(client)
    channel = create_channel(client)
    model = create_model(client, channel["id"])
    for kind, record_id in [("channels", channel["id"]), ("models", model["id"])]:
        assert client.delete(f"{ADMIN_API}/{kind}/{record_id}/").status_code == 403
    assert register_member(client, "ordinary-member").status_code == 201
    for kind, record_id in [("channels", channel["id"]), ("models", model["id"])]:
        assert delete(client, kind, record_id).status_code == 403


def test_bulk_save_commits_model_deletions_with_edits_and_keeps_history(client):
    login_admin(client)
    channel = create_channel(client)
    removed = create_model(client, channel["id"], "removed", is_default=True)
    kept = create_model(client, channel["id"], "kept")
    task, _ = submit(client, removed["id"])
    with client.app.state.session_factory.begin() as db:
        job = db.get(Job, UUID(task["id"]))
        job.status, job.finished_at = "failed", utc_now()
    edited = {**model_payload(channel["id"], "kept", is_default=True), "name": "更新名称"}
    edited.pop("channel_id")
    endpoint = f"{ADMIN_API}/channels/{channel['id']}/models/"
    body = {"models": [edited], "deleted_model_ids": [removed["id"]]}
    # 重复提交同一批数据允许重试，不重建已删除配置或改变保留模型的编号。
    for _ in range(2):
        response = client.put(endpoint, headers=csrf(client), json=body)
        assert response.status_code == 200, response.text
        assert [row["id"] for row in response.json()["models"]] == [kept["id"]]
        assert response.json()["models"][0]["name"] == "更新名称"
        assert response.json()["models"][0]["is_default"]
    with client.app.state.session_factory() as db:
        assert db.get(ImageModel, removed["id"]) is None
        history = db.get(Job, UUID(task["id"]))
        assert history.model_id == removed["id"]
        assert history.model_name == removed["name"]
    assert client.get(f"/api/jobs/{task['id']}/").status_code == 200


@pytest.mark.parametrize("state", ["queued", "running"])
def test_bulk_model_delete_conflict_leaves_all_model_changes_unsaved(client, state):
    login_admin(client)
    channel = create_channel(client)
    active = create_model(client, channel["id"], "active", is_default=True)
    unused = create_model(client, channel["id"], "unused")
    kept = create_model(client, channel["id"], "kept")
    task, _ = submit(client, active["id"])
    with client.app.state.session_factory.begin() as db:
        db.get(Job, UUID(task["id"])).status = state
    before = client.get(f"{ADMIN_API}/models/").json()
    edited = {**model_payload(channel["id"], "kept", is_default=True), "name": "不得部分保存"}
    edited.pop("channel_id")
    response = client.put(
        f"{ADMIN_API}/channels/{channel['id']}/models/",
        headers=csrf(client),
        json={"models": [edited], "deleted_model_ids": [unused["id"], active["id"]]},
    )
    assert response.status_code == 409 and "任务" in response.json()["error"]
    assert client.get(f"{ADMIN_API}/models/").json() == before
    assert next(row for row in before if row["id"] == kept["id"])["name"] == "kept"


def test_bulk_model_deletion_rejects_other_channels_and_conflicting_edits(client):
    login_admin(client)
    channel = create_channel(client)
    model = create_model(client, channel["id"])
    other = client.post(
        f"{ADMIN_API}/channels/",
        headers=csrf(client),
        json={**CHANNEL_DATA, "name": "其他渠道", "api_key": "other-private-key"},
    ).json()
    foreign = create_model(client, other["id"])
    endpoint = f"{ADMIN_API}/channels/{channel['id']}/models/"
    before = client.get(f"{ADMIN_API}/models/").json()
    assert (
        client.put(
            endpoint,
            headers=csrf(client),
            json={"models": [], "deleted_model_ids": [foreign["id"]]},
        ).status_code
        == 422
    )
    settings = {key: value for key, value in model.items() if key not in {"id", "channel_id"}}
    assert (
        client.put(
            endpoint,
            headers=csrf(client),
            json={"models": [settings], "deleted_model_ids": [model["id"]]},
        ).status_code
        == 422
    )
    for invalid in [[model["id"], model["id"]], [0], [-1], [2147483648]]:
        assert (
            client.put(
                endpoint,
                headers=csrf(client),
                json={"models": [], "deleted_model_ids": invalid},
            ).status_code
            == 422
        )
    assert client.get(f"{ADMIN_API}/models/").json() == before
