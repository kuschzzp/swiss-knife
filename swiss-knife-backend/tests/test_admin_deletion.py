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
