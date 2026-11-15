import uuid
from datetime import timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image

from app.db import utc_now
from app.main import create_app
from app.models import Channel, DailyUsage, Job, User
from app.providers import GeneratedImage
from app.secrets import decrypt_key
from app.settings import Settings
from app.worker import clean_storage, process_next_job

ADMIN = {"username": "studio-admin", "password": "test-admin-password"}
ADMIN_API = "/api/admin"
CHANNEL_DATA = {
    "name": "测试渠道",
    "base_url": "https://images.example.test/v1/",
    "protocol": "openai",
    "reference_field": "image[]",
    "enabled": True,
}


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'admin.sqlite3'}",
        secret_key="admin-test-signing-key-000000000000",
        channel_key=Fernet.generate_key().decode(),
        media_root=tmp_path / "media",
        admin_username=ADMIN["username"],
        admin_password=ADMIN["password"],
        allowed_hosts="testserver",
        secure_cookies=False,
    )
    with TestClient(create_app(settings)) as browser:
        yield browser


def csrf(client):
    return {"X-CSRFToken": client.cookies["csrftoken"]}


def login_admin(client):
    client.get("/api/session/")
    response = client.post(f"{ADMIN_API}/login/", json=ADMIN, headers=csrf(client))
    assert response.status_code == 200, response.text
    assert response.json()["user"]["is_superuser"]


def create_channel(client):
    response = client.post(
        f"{ADMIN_API}/channels/", json={**CHANNEL_DATA, "api_key": "test-private-key"}, headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_requires_superuser_and_csrf(client):
    response = client.get(f"{ADMIN_API}/dashboard/")
    assert response.status_code == 401
    client.get("/api/session/")
    assert client.post(f"{ADMIN_API}/login/", json=ADMIN).status_code == 403
    wrong = client.post(
        f"{ADMIN_API}/login/", json={**ADMIN, "password": "incorrect-password"}, headers=csrf(client),
    )
    assert wrong.status_code == 401
    creator = {"username": "creator", "password": "test-creator-password"}
    signup = client.post(
        "/api/register/", json=creator, headers=csrf(client),
    )
    assert signup.status_code in {200, 201}, signup.text
    assert client.get(f"{ADMIN_API}/dashboard/").status_code == 403
    session_token = client.cookies["sessionid"]
    assert client.post(f"{ADMIN_API}/login/", json=creator, headers=csrf(client)).status_code == 403
    assert client.cookies["sessionid"] == session_token
    login_admin(client)
    assert client.get(f"{ADMIN_API}/dashboard/").status_code == 200
    assert client.post(f"{ADMIN_API}/channels/", json={**CHANNEL_DATA, "api_key": "hidden"}).status_code == 403
    assert client.get(f"{ADMIN_API}/channels/").json() == []
    assert client.post("/api/logout/", headers=csrf(client)).status_code == 200
    assert client.get(f"{ADMIN_API}/dashboard/").status_code == 401


def test_channel_key_is_write_only_and_blank_edit_preserves_it(client):
    login_admin(client)
    rejected = client.post(
        f"{ADMIN_API}/channels/",
        json={**CHANNEL_DATA, "api_key": {"value": "private-malformed-input"}},
        headers=csrf(client),
    )
    assert rejected.status_code == 422
    assert "private-malformed-input" not in rejected.text

    channel = create_channel(client)
    assert channel["base_url"] == CHANNEL_DATA["base_url"].rstrip("/")
    assert channel["has_api_key"]
    assert "api_key" not in channel and "api_key_ciphertext" not in channel
    channel_path = f'{ADMIN_API}/channels/{channel["id"]}/'
    response = client.put(channel_path, json={**CHANNEL_DATA, "api_key": "", "enabled": False}, headers=csrf(client))
    assert response.status_code == 200, response.text
    assert response.json()["has_api_key"] and not response.json()["enabled"]

    with client.app.state.session_factory() as db:
        stored = db.get(Channel, channel["id"]).api_key_ciphertext
        assert stored != "test-private-key"
        assert decrypt_key(stored, client.app.state.settings.channel_key) == "test-private-key"
    assert client.delete(channel_path, headers=csrf(client)).status_code == 204


def test_model_switch_preserves_a_single_default_and_protects_channel(client):
    login_admin(client)
    channel_id = create_channel(client)["id"]
    payload = {
        "channel_id": channel_id,
        "upstream_model": "image-a",
        "name": "模型 A",
        "sizes": ["1024x1024"],
        "max_images": 2,
        "enabled": True,
        "is_default": True,
        "supports_reference": False,
    }
    endpoint = f"{ADMIN_API}/models/"
    first = client.post(endpoint, json=payload, headers=csrf(client))
    second = client.post(
        endpoint, json={**payload, "upstream_model": "image-b", "name": "模型 B"}, headers=csrf(client),
    )
    assert first.status_code == second.status_code == 201, (first.text, second.text)
    first_id, second_id = first.json()["id"], second.json()["id"]
    assert [model["id"] for model in client.get(endpoint).json() if model["is_default"]] == [second_id]
    assert client.post(endpoint, json=payload, headers=csrf(client)).status_code == 409
    assert [model["id"] for model in client.get(endpoint).json() if model["is_default"]] == [second_id]
    assert client.put(f"{endpoint}{first_id}/", json=payload, headers=csrf(client)).status_code == 200
    assert [model["id"] for model in client.get(endpoint).json() if model["is_default"]] == [first_id]
    assert client.delete(f"{ADMIN_API}/channels/{channel_id}/", headers=csrf(client)).status_code == 409


def test_template_admin_updates_public_catalog(client):
    login_admin(client)
    endpoint = f"{ADMIN_API}/templates/"
    body = {"name": "管理测试模板", "category": "摄影", "prompt": "漫射光静物摄影", "order": 2}
    response = client.post(endpoint, json=body, headers=csrf(client))
    assert response.status_code == 201, response.text
    template_id = response.json()["id"]
    assert any(template["id"] == template_id for template in client.get("/api/templates/").json())

    path = f"{endpoint}{template_id}/"
    response = client.put(path, json={**body, "enabled": False}, headers=csrf(client))
    assert response.status_code == 200 and not response.json()["enabled"]
    assert not any(template["id"] == template_id for template in client.get("/api/templates/").json())
    assert client.delete(path, headers=csrf(client)).status_code == 204


def test_policy_and_job_dashboard_use_current_database_state(client):
    login_admin(client)
    policy = {"daily_user_limit": 7, "daily_site_limit": 75}
    response = client.put(f"{ADMIN_API}/policy/", json=policy, headers=csrf(client))
    assert response.status_code == 200 and response.json() == policy
    assert client.get(f"{ADMIN_API}/policy/").json() == policy

    now = utc_now()
    today = now.astimezone(ZoneInfo("Asia/Shanghai")).date()
    with client.app.state.session_factory() as db:
        user = db.query(User).filter_by(is_superuser=True).one()
        job = Job(
            user_id=user.id,
            model_id=1,
            model_name="历史模型",
            upstream_model="image-a",
            request_id=uuid.uuid4(),
            prompt="测试提示词",
            size="1024x1024",
            count=1,
            quota_date=today - timedelta(days=1),
            status="succeeded",
            created_at=now - timedelta(days=1),
            finished_at=now,
            expires_at=now + timedelta(days=7),
        )
        db.add_all([job, DailyUsage(date=today, scope="site", used=3, reserved=2)])
        db.commit()

    dashboard = client.get(f"{ADMIN_API}/dashboard/").json()
    assert dashboard["succeeded_today"] == 1
    assert (dashboard["daily_site_used"], dashboard["daily_site_reserved"]) == (3, 2)
    records = client.get(f"{ADMIN_API}/jobs/?status=succeeded").json()
    assert records["next_page"] is None
    assert records["items"][0]["username"] == ADMIN["username"]
    assert client.get(f"{ADMIN_API}/jobs/?status=failed").json()["items"] == []


def test_reference_job_reserves_quota_and_serves_private_images_until_expiration(client, monkeypatch):
    login_admin(client)
    channel_id = create_channel(client)["id"]
    response = client.post(f"{ADMIN_API}/models/", headers=csrf(client), json={
        "channel_id": channel_id, "upstream_model": "image-a", "name": "模型 A",
        "sizes": ["1024x1024"], "max_images": 2, "supports_reference": True,
    })
    assert response.status_code == 201, response.text
    model_id = response.json()["id"]
    assert client.put(f"{ADMIN_API}/policy/", headers=csrf(client), json={
        "daily_user_limit": 2, "daily_site_limit": 2,
    }).status_code == 200

    def register(username):
        assert client.post("/api/register/", headers=csrf(client), json={
            "username": username, "password": "test-creator-password",
        }).status_code == 201

    register("creator")
    output = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(output, format="PNG")
    png = output.getvalue()
    submission = {
        "request_id": str(uuid.uuid4()), "model": model_id,
        "prompt": "蓝色静物", "size": "1024x1024", "count": 2,
    }
    files = {"reference": ("reference.png", png, "image/png")}
    queued = client.post("/api/jobs/", headers=csrf(client), data=submission, files=files)
    assert queued.status_code == 202, queued.text
    job_id = queued.json()["id"]
    retry = client.post("/api/jobs/", headers=csrf(client), data=submission, files=files)
    assert retry.status_code == 200 and retry.json()["id"] == job_id
    blocked = client.post("/api/jobs/", headers=csrf(client), data={**submission, "request_id": str(uuid.uuid4())})
    assert blocked.status_code == 429
    assert client.get("/api/session/").json()["quota"]["remaining"] == 0

    def generate(protocol, **options):
        assert protocol == "openai"
        assert options["reference"].data == png
        assert options["count"] == 2
        return [GeneratedImage(png, "image/png", "png")]

    monkeypatch.setattr("app.worker.generate_images", generate)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    assert not process_next_job(factory, settings)
    result = client.get(f"/api/jobs/{job_id}/").json()
    assert result["status"] == "succeeded"
    assert client.get("/api/session/").json()["quota"]["remaining"] == 1
    assert client.get("/api/jobs/").json()["items"][0]["id"] == job_id
    download = result["images"][0]["download_url"]
    image = client.get(download)
    assert image.content == png and image.headers["content-disposition"].startswith("attachment;")
    directory = settings.media_root / "jobs" / job_id
    assert not (directory / "reference.png").exists()

    register("other-creator")
    assert client.get(download).status_code == 404
    assert client.get(f"/api/jobs/{job_id}/").status_code == 404
    monkeypatch.setattr("app.worker.utc_now", lambda: utc_now() + timedelta(days=8))
    clean_storage(factory, settings)
    with factory() as db:
        assert db.get(Job, uuid.UUID(job_id)) is None
    assert not directory.exists()
