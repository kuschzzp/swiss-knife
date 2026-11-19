import json
import uuid
from datetime import timedelta
from io import BytesIO

import httpx2 as httpx
import pytest
from PIL import Image
from sqlalchemy import select
from support import (
    ADMIN,
    ADMIN_API,
    create_channel,
    csrf,
    login_admin,
    model_payload,
    register_member,
)

from app.generation.execution import clean_storage
from app.persistence.database import utc_now
from app.persistence.models import GeneratedAsset, Job, User
from app.providers.catalog import CatalogError, discover_models


def test_catalog_is_bounded_and_does_not_expose_provider_body(monkeypatch):

    def handler(request):
        assert request.url.path == "/v1/models"
        assert request.headers["authorization"] == "Bearer private-test-key"
        payload = {
            "data": [
                {"id": "gpt-image-2.6-flare"},
                {"id": "text-model"},
                {"id": "gpt-image-2.6-flare"},
                {"id": "invalid\nmodel"},
                {"id": 5},
            ]
        }
        return httpx.Response(
            200,
            stream=httpx.ByteStream(json.dumps(payload).encode()),
            headers={"Content-Type": "application/json"},
        )

    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: httpx.MockTransport(handler),
    )
    models = discover_models("https://channel.test/v1", "private-test-key")
    assert models == [
        {"upstream_model": "gpt-image-2.6-flare", "image_candidate": True},
        {"upstream_model": "text-model", "image_candidate": False},
    ]

    monkeypatch.setattr("app.providers.catalog.MAX_CATALOG_BYTES", 8)
    with pytest.raises(CatalogError) as error:
        discover_models("https://channel.test/v1", "private-test-key")
    assert "private-test-key" not in str(error.value)


def test_discovery_and_bulk_selection_preserve_existing_model_identity(client, monkeypatch):
    login_admin(client)
    channel = create_channel(client)
    first = client.post(
        f"{ADMIN_API}/models/",
        json=model_payload(channel["id"], is_default=True),
        headers=csrf(client),
    ).json()
    discovery = f"{ADMIN_API}/channels/{channel['id']}/discover/"
    monkeypatch.setattr(
        "app.admin.services.channels.discover_catalog",
        lambda *_: {
            "models": [
                {"upstream_model": "image-b", "image_candidate": True},
                {"upstream_model": "text-model", "image_candidate": False},
            ],
            "source": "remote",
            "notice": "test catalog",
        },
    )
    result = client.post(discovery, headers=csrf(client)).json()["models"]
    existing = next(row for row in result if row["upstream_model"] == "image-a")
    assert existing["missing"] and existing["configured"] and existing["enabled"]
    assert all(not row["enabled"] for row in result if not row["configured"])
    assert len(client.get(f"{ADMIN_API}/models/").json()) == 1

    endpoint = f"{ADMIN_API}/channels/{channel['id']}/models/"
    body = model_payload(channel["id"], "image-b", is_default=True)
    body.pop("channel_id")
    saved = client.put(endpoint, json={"models": [body]}, headers=csrf(client))
    assert saved.status_code == 200, saved.text
    rows = {row["upstream_model"]: row for row in saved.json()["models"]}
    assert rows["image-a"]["id"] == first["id"]
    assert not rows["image-a"]["enabled"] and not rows["image-a"]["is_default"]
    assert rows["image-b"]["enabled"] and rows["image-b"]["is_default"]
    before = client.get(f"{ADMIN_API}/models/").json()
    assert (
        client.put(endpoint, json={"models": [body, body]}, headers=csrf(client)).status_code == 422
    )
    assert client.get(f"{ADMIN_API}/models/").json() == before

    def fail(*_):
        raise CatalogError("无法读取渠道模型目录，请检查地址和网络。")

    before = client.get(f"{ADMIN_API}/models/").json()
    monkeypatch.setattr("app.admin.services.channels.discover_catalog", fail)
    assert client.post(discovery, headers=csrf(client)).status_code == 502
    assert client.get(f"{ADMIN_API}/models/").json() == before


def test_template_example_is_real_validated_private_and_persistent(client, monkeypatch):
    login_admin(client)
    body = {"name": "示例图模板", "category": "摄影", "prompt": "# 构图\n\n蓝色杯子"}
    template = client.post(f"{ADMIN_API}/templates/", json=body, headers=csrf(client)).json()
    assert template["example_image_url"] is None
    path = f"{ADMIN_API}/templates/{template['id']}/example/"
    output = BytesIO()
    Image.new("RGB", (16, 8), "blue").save(output, format="PNG")
    uploaded = client.post(
        path,
        files={"image": ("../../untrusted.png", output.getvalue(), "image/png")},
        headers=csrf(client),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["example_image_url"]
    image = client.get(url)
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    assert Image.open(BytesIO(image.content)).size == (16, 8)
    files = list((client.app.state.settings.media_root / "templates").iterdir())
    assert len(files) == 1 and files[0].suffix == ".webp"
    assert (
        client.post(
            path, files={"image": ("invalid.png", b"invalid", "image/png")}, headers=csrf(client)
        ).status_code
        == 400
    )
    assert client.get(url).content == image.content
    monkeypatch.setattr("app.generation.execution.utc_now", lambda: utc_now() + timedelta(days=8))
    clean_storage(client.app.state.session_factory, client.app.state.settings)
    assert client.get(url).status_code == 200

    assert (
        client.put(
            f"{ADMIN_API}/templates/{template['id']}/",
            json={**body, "enabled": False},
            headers=csrf(client),
        ).status_code
        == 200
    )
    assert client.get(url).status_code == 200
    client.post("/api/logout/", json={}, headers=csrf(client))
    assert client.get(url).status_code == 401
    register_member(client, **{"username": "image-viewer", "password": "image-viewer-password"})
    assert client.get(url).status_code == 404
    login_admin(client)
    deleted = client.delete(path, headers=csrf(client))
    assert deleted.status_code == 200 and deleted.json()["example_image_url"] is None
    assert client.get(url).status_code == 404 and not files[0].exists()


def test_dashboard_and_job_details_use_real_timestamps_assets_and_filters(client):
    login_admin(client)
    channel = create_channel(client)
    now = utc_now()
    with client.app.state.session_factory() as db:
        user = db.query(User).filter_by(username=ADMIN["username"]).one()
        common = dict(
            user_id=user.id,
            channel_id=channel["id"],
            channel_name="快线 2",
            model_id=1,
            model_name="实际模型",
            upstream_model="image-a",
            size="1024x1024",
            count=2,
            quota_date=now.date(),
            quota_exempt=True,
            expires_at=now + timedelta(days=7),
            started_at=now - timedelta(seconds=10),
            finished_at=now,
        )
        first = Job(
            **common,
            id=uuid.uuid4(),
            request_id=uuid.uuid4(),
            prompt="# 产品\n蓝色杯子",
            status="succeeded",
            created_at=now - timedelta(days=8),
            reference_extension="png",
        )
        failed = Job(
            **common,
            id=uuid.uuid4(),
            request_id=uuid.uuid4(),
            prompt="失败测试",
            status="failed",
            error="渠道限流",
            created_at=now - timedelta(seconds=20),
        )
        db.add_all([first, failed])
        db.flush()
        db.add_all(
            [
                GeneratedAsset(
                    job_id=first.id, position=position, extension="png", content_type="image/png"
                )
                for position in range(2)
            ]
        )
        db.commit()
        first_id = first.id
    dashboard = client.get(f"{ADMIN_API}/dashboard/").json()
    assert len(dashboard["trend"]) == 7
    assert dashboard["trend"][-1]["succeeded"] == dashboard["trend"][-1]["failed"] == 1
    assert dashboard["trend"][-1]["images"] == dashboard["total_images"] == 2
    assert dashboard["success_rate"] == 50 and dashboard["average_duration_seconds"] == 10
    assert dashboard["model_usage"] == [{"model": "实际模型", "count": 1}]
    statuses = {row["status"]: row["count"] for row in dashboard["statuses"]}
    assert statuses["succeeded"] == 0 and statuses["failed"] == 1
    endpoint = f"{ADMIN_API}/jobs/"
    result = client.get(endpoint, params={"q": "蓝色杯子", "channel_id": channel["id"]}).json()
    assert result["total"] == 1 and result["page"] == 1 and result["page_size"] == 24
    detail = client.get(f"{endpoint}{first_id}/").json()
    assert detail["has_reference"] and detail["quota_exempt"] and detail["actual_count"] == 2
    assert detail["channel_name"] == "快线 2" and detail["duration_seconds"] == 10
    assert client.get(endpoint, params={"q": str(first_id)}).json()["total"] == 1
    assert client.get(endpoint, params={"q": "%"}).json()["total"] == 0
    assert (
        client.get(
            endpoint, params={"created_from": "2026-11-15", "created_to": "2026-11-14"}
        ).status_code
        == 422
    )


def test_dashboard_merges_legacy_failure_into_one_consistent_category(client):
    """旧待确认与新失败同时存在时，图例、趋势、今日失败和成功率采用相同口径。"""
    from app.admin.services.dashboard import dashboard

    login_admin(client)
    now = utc_now()
    with client.app.state.session_factory.begin() as db:
        user = db.scalar(select(User).where(User.username == ADMIN["username"]))
        for status, seconds in [("failed", 10), ("uncertain", 20), ("succeeded", 30)]:
            db.add(
                Job(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    request_id=uuid.uuid4(),
                    model_id=1,
                    model_name="统计测试",
                    upstream_model="test-image",
                    prompt="统计状态合并测试",
                    size="auto",
                    count=1,
                    quota_date=now.date(),
                    quota_exempt=True,
                    status=status,
                    created_at=now - timedelta(minutes=1),
                    started_at=now - timedelta(seconds=seconds),
                    finished_at=now,
                    expires_at=now + timedelta(days=7),
                )
            )
        db.flush()
        result = dashboard(db)
    assert result["statuses"] == [
        {"status": "queued", "count": 0},
        {"status": "running", "count": 0},
        {"status": "succeeded", "count": 1},
        {"status": "failed", "count": 2},
    ]
    assert result["failed_today"] == result["trend"][-1]["failed"] == 2
    assert result["success_rate"] == 33.3
    assert result["average_duration_seconds"] == 20
