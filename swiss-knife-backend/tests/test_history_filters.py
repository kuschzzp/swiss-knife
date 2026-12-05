"""前台生成记录筛选、分页与用户数据隔离。"""

from datetime import timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from support import create_channel, login_admin, model_payload, register_member

from app.persistence.database import utc_now
from app.persistence.models import Job, User


def seed_job(client, username, *, prompt, status, created_at):
    with client.app.state.session_factory.begin() as db:
        user = db.query(User).filter_by(username=username).one()
        db.add(
            Job(
                user_id=user.id,
                model_id=1,
                model_name="历史模型",
                upstream_model="image-a",
                request_id=uuid4(),
                prompt=prompt,
                size="1024x1024",
                count=1,
                quota_date=created_at.date(),
                status=status,
                created_at=created_at,
                finished_at=created_at if status in {"failed", "succeeded"} else None,
                expires_at=created_at + timedelta(days=7),
            )
        )


def test_history_filters_status_search_date_and_isolates_user(client):
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/",
        json=model_payload(channel["id"]),
        headers={"X-CSRFToken": client.cookies["csrftoken"]},
    )
    assert model.status_code == 201
    assert register_member(client, "history-member").status_code == 201

    now = utc_now()
    zone = ZoneInfo("Asia/Shanghai")
    seed_job(client, "history-member", prompt="红色玻璃花瓶", status="succeeded", created_at=now)
    seed_job(
        client,
        "history-member",
        prompt="蓝色玻璃花瓶",
        status="failed",
        created_at=now - timedelta(days=1),
    )
    seed_job(client, "studio-admin", prompt="管理员的玻璃花瓶", status="failed", created_at=now)

    all_jobs = client.get("/api/jobs/").json()
    assert all_jobs["total"] == 2
    assert all_jobs["page"] == 1 and all_jobs["page_size"] == 24
    assert all_jobs["next_page"] is None

    failed = client.get("/api/jobs/?status=failed").json()
    assert failed["total"] == 1
    assert failed["items"][0]["prompt"] == "蓝色玻璃花瓶"

    found = client.get("/api/jobs/?q=玻璃花瓶").json()
    assert found["total"] == 2

    day = now.astimezone(zone).date().isoformat()
    today = client.get(f"/api/jobs/?created_from={day}&created_to={day}").json()
    assert today["total"] == 1
    assert today["items"][0]["prompt"] == "红色玻璃花瓶"

    invalid = client.get("/api/jobs/?created_from=2026-12-05&created_to=2026-12-04")
    assert invalid.status_code == 422


def test_history_pagination_is_stable_when_creation_times_match(client):
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/",
        json=model_payload(channel["id"]),
        headers={"X-CSRFToken": client.cookies["csrftoken"]},
    )
    assert model.status_code == 201
    assert register_member(client, "history-pagination").status_code == 201

    now = utc_now()
    for index in range(25):
        seed_job(
            client,
            "history-pagination",
            prompt=f"分页测试 {index}",
            status="succeeded",
            created_at=now,
        )

    first = client.get("/api/jobs/", params={"q": "分页测试"}).json()
    second = client.get("/api/jobs/", params={"q": "分页测试", "page": 2}).json()
    assert first["total"] == second["total"] == 25
    assert first["next_page"] == 2 and second["next_page"] is None
    assert len(first["items"]) == 24 and len(second["items"]) == 1
    ids = [job["id"] for job in first["items"] + second["items"]]
    assert len(set(ids)) == 25
    assert ids == sorted(ids, reverse=True)

    missing = client.get("/api/jobs/", params={"page": 3}).json()
    assert missing["items"] == [] and missing["total"] == 25


def test_failure_filter_includes_legacy_failures_in_personal_and_admin_lists(client):
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/",
        json=model_payload(channel["id"]),
        headers={"X-CSRFToken": client.cookies["csrftoken"]},
    )
    assert model.status_code == 201
    now = utc_now()
    for status in ("failed", "uncertain", "running", "succeeded"):
        seed_job(client, "studio-admin", prompt=status, status=status, created_at=now)

    for endpoint in ("/api/jobs/", "/api/admin/jobs/"):
        response = client.get(endpoint, params={"status": "failed"})
        assert response.status_code == 200
        result = response.json()
        assert result["total"] == 2
        assert {job["prompt"] for job in result["items"]} == {"failed", "uncertain"}
