"""后台入口的角色边界和普通注册账号每日 50 张额度，全部使用隔离数据库。"""

import re
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from support import (
    ADMIN_API,
    create_channel,
    csrf,
    login_admin,
    model_payload,
    register_member,
    registration_payload,
)

from app.generation.quota import quota_today, user_scope
from app.persistence.database import utc_now
from app.persistence.models import DailyUsage, Job, User
from app.persistence.schema import initialize_admin


def quota_payload(limit, remaining):
    return {
        "limit": limit,
        "remaining": remaining,
        "free_remaining": remaining,
        "credit_balance": 0,
        "credit_reserved": 0,
        "credit_available": 0,
    }


@pytest.mark.parametrize("signed_in", [False, True])
def test_every_admin_business_endpoint_rejects_anonymous_and_regular_accounts(client, signed_in):
    client.get("/api/session/")
    if signed_in:
        assert register_member(client, "regular-member").status_code == 201
    expected = 403 if signed_in else 401
    checked = 0
    for path, methods in client.app.openapi()["paths"].items():
        if not path.startswith("/api/admin/") or path.startswith("/api/admin/login/"):
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in methods:
            if method not in {"get", "post", "put", "delete"}:
                continue
            response = client.request(method, url, headers=csrf(client), json={})
            assert response.status_code == expected, (method, path, response.text)
            checked += 1
    assert checked > 20


def test_only_bootstrap_creates_admin_and_registration_cannot_claim_privileges(client):
    settings = client.app.state.settings
    with client.app.state.session_factory.begin() as db:
        initialize_admin(db, settings)
        initialize_admin(db, settings)
        admins = list(db.scalars(select(User).where(User.is_superuser.is_(True))))
        assert [user.username for user in admins] == [settings.admin_username]
    payload = registration_payload(
        client,
        username="forged-admin",
        is_superuser=True,
        is_staff=True,
        quota_exempt=True,
        daily_user_limit=999999,
    )
    response = client.post("/api/register/", headers=csrf(client), json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["user"] == {"username": "forged-admin", "is_superuser": False}
    assert response.json()["quota"] == quota_payload(50, 50)
    with client.app.state.session_factory() as db:
        member = db.scalar(select(User).where(User.username_key == "forged-admin"))
        assert not member.is_superuser
        with pytest.raises(RuntimeError, match="regular account"):
            initialize_admin(db, settings.model_copy(update={"admin_username": member.username}))
        with pytest.raises(RuntimeError, match="existing administrator"):
            initialize_admin(db, settings.model_copy(update={"admin_username": "another-admin"}))
        assert len(list(db.scalars(select(User).where(User.is_superuser.is_(True))))) == 1
    reserved = registration_payload(client, username=settings.admin_username.upper())
    assert client.post("/api/register/", headers=csrf(client), json=reserved).status_code == 400


def test_fiftieth_image_is_allowed_fifty_first_blocked_and_next_day_resets(client, monkeypatch):
    login_admin(client)
    assert client.get("/api/session/").json()["quota"] == quota_payload(None, None)
    channel = create_channel(client)
    model = client.post(
        f"{ADMIN_API}/models/",
        headers=csrf(client),
        json=model_payload(channel["id"], max_images=2),
    )
    assert model.status_code == 201, model.text
    registered = register_member(client, "quota-member")
    assert registered.status_code == 201
    assert registered.json()["quota"] == quota_payload(50, 50)
    today = quota_today()
    with client.app.state.session_factory.begin() as db:
        member = db.scalar(select(User).where(User.username_key == "quota-member"))
        member_id = member.id
        for scope in ("site", user_scope(member_id)):
            db.add(DailyUsage(date=today, scope=scope, used=49, reserved=0))

    def create(count, request_id=None):
        return client.post(
            "/api/jobs/",
            headers=csrf(client),
            data={
                "request_id": request_id or str(uuid4()),
                "model": model.json()["id"],
                "prompt": "离线额度边界检查",
                "size": "1024x1024",
                "count": count,
                "quota_exempt": "true",
                "is_superuser": "true",
            },
        )

    assert create(2).status_code == 429
    assert client.get("/api/session/").json()["quota"] == quota_payload(50, 1)
    request_id = str(uuid4())
    fiftieth = create(1, request_id)
    assert fiftieth.status_code == 202, fiftieth.text
    repeated = create(1, request_id)
    assert repeated.status_code == 200 and repeated.json()["id"] == fiftieth.json()["id"]
    assert client.get("/api/session/").json()["quota"] == quota_payload(50, 0)
    blocked = create(1)
    assert blocked.status_code == 429 and "免费额度和永久余额不足" in blocked.json()["error"]
    with client.app.state.session_factory() as db:
        tasks = list(db.scalars(select(Job).where(Job.user_id == member_id)))
        assert len(tasks) == 1 and not tasks[0].quota_exempt
        for usage in db.scalars(select(DailyUsage)):
            assert (usage.used, usage.reserved) == (49, 1)

    tomorrow = utc_now() + timedelta(days=1)
    monkeypatch.setattr("app.generation.quota.utc_now", lambda: tomorrow)
    assert client.get("/api/session/").json()["quota"] == quota_payload(50, 50)
    assert create(2).status_code == 202
    assert client.get("/api/session/").json()["quota"] == quota_payload(50, 48)

    login_admin(client)
    assert client.get("/api/session/").json()["quota"] == quota_payload(None, None)
    admin_job = create(1)
    assert admin_job.status_code == 202
    with client.app.state.session_factory() as db:
        assert db.get(Job, UUID(admin_job.json()["id"])).quota_exempt
