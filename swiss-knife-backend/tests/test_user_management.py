"""账号管理、会话撤销和配额共享规则的隔离回归，不调用真实上游。"""

from uuid import UUID

from sqlalchemy import select
from support import (
    create_channel,
    csrf,
    login_admin,
    login_payload,
    model_payload,
    register_member,
    submit,
)

from app.generation import execution
from app.generation.quota import quota_today
from app.persistence.models import (
    AdminEvent,
    DailyUsage,
    Job,
    StudioPolicy,
    User,
    UserQuotaOverride,
)
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database
from app.providers import GeneratedImage

API = "/api/admin"


def member(client, username="managed-member"):
    assert register_member(client, username).status_code == 201
    cookie = "; ".join(f"{key}={value}" for key, value in client.cookies.items())
    login_admin(client)
    row = client.get(f"{API}/users/?q={username}").json()["items"][0]
    return row, cookie


def detail(client, user_id):
    response = client.get(f"{API}/users/{user_id}/")
    assert response.status_code == 200, response.text
    return response.json()


def quota(client, row, value):
    return client.put(
        f"{API}/users/{row['id']}/quota/",
        headers=csrf(client),
        json={
            "expected_version": row["version"],
            "expected_policy_version": row["quota"]["policy_version"],
            "daily_limit": value,
        },
    )


def policy(client, user_limit, site_limit):
    body = {"daily_user_limit": user_limit, "daily_site_limit": site_limit}
    preview = client.post(f"{API}/policy/preview/", json=body, headers=csrf(client))
    assert preview.status_code == 200, preview.text
    return client.put(
        f"{API}/policy/",
        json={**body, "preview_token": preview.json()["preview_token"]},
        headers=csrf(client),
    )


def login_member(client, username="managed-member", password="test-member-password"):
    payload = login_payload(client, username=username, password=password)
    return client.post("/api/login/", json=payload, headers=csrf(client))


def model(client):
    login_admin(client)
    channel = create_channel(client)
    response = client.post(
        f"{API}/models/", json=model_payload(channel["id"], max_images=2), headers=csrf(client)
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_user_queries_recent_login_and_protected_administrator(client):
    row, _ = member(client)
    register_member(client, "managed-other")
    login_admin(client)
    page = client.get(f"{API}/users/?q=managed-&sort=usage").json()
    assert page["total"] == 2
    assert page["stats"] == {"total": 2, "active": 2, "banned": 0, "custom": 0}
    assert all(item["last_login_at"] is None for item in page["items"])
    assert client.get(f"{API}/users/?q=%25").json()["total"] == 0
    assert client.get(f"{API}/users/?quota=custom").json()["items"] == []
    assert login_member(client).status_code == 200
    login_admin(client)
    assert detail(client, row["id"])["user"]["last_login_at"] is not None
    assert all(not item["is_superuser"] for item in client.get(f"{API}/users/").json()["items"])
    with client.app.state.session_factory() as db:
        admin_id = db.scalar(select(User.id).where(User.is_superuser.is_(True)))
    admin = detail(client, admin_id)["user"]
    for path, body, method in (
        ("status", {"is_active": False, "reason": "不能封禁管理员"}, "put"),
        ("reset-password", {}, "post"),
        (
            "quota",
            {"daily_limit": 0, "expected_policy_version": admin["quota"]["policy_version"]},
            "put",
        ),
    ):
        response = getattr(client, method)(
            f"{API}/users/{admin['id']}/{path}/",
            json={"expected_version": admin["version"], **body},
            headers=csrf(client),
        )
        assert response.status_code == 403
    assert client.get(f"{API}/users/999999/").status_code == 404


def test_reset_revokes_old_sessions_and_enforces_password_change_on_server(client):
    row, old_cookie = member(client)
    reset = client.post(
        f"{API}/users/{row['id']}/reset-password/",
        json={"expected_version": row["version"]},
        headers=csrf(client),
    )
    assert reset.status_code == 200, reset.text
    assert "no-store" in reset.headers["cache-control"]
    temporary = reset.json()["temporary_password"]
    assert client.get("/api/session/", headers={"Cookie": old_cookie}).json()["user"] is None
    with client.app.state.session_factory() as db:
        event = db.scalar(select(AdminEvent).where(AdminEvent.action == "user.password_reset"))
        assert temporary not in str((event.before, event.after, event.reason))
    assert login_member(client).status_code == 401
    login = login_member(client, password=temporary)
    assert login.status_code == 200 and login.json()["user"]["must_change_password"]
    assert client.get("/api/jobs/").status_code == 403
    assert client.post("/api/profile/avatar/", headers=csrf(client)).status_code == 403
    body = {
        "current_password": temporary,
        "new_password": temporary,
        "password_confirmation": temporary,
    }
    assert client.post("/api/profile/password/", json=body, headers=csrf(client)).status_code == 400
    body.update(
        new_password="a-new-personal-password", password_confirmation="a-new-personal-password"
    )
    changed = client.post("/api/profile/password/", json=body, headers=csrf(client))
    assert changed.status_code == 200 and not changed.json()["user"].get(
        "must_change_password", False
    )
    assert client.get("/api/jobs/").status_code == 200
    login_admin(client)
    info = detail(client, row["id"])
    assert not info["user"]["must_change_password"]
    assert "temporary_password" not in str(info)


def test_individual_override_is_used_by_session_submission_zero_and_restore(client):
    model_id = model(client)
    row, _ = member(client)
    response = quota(client, row, 1)
    assert response.status_code == 200, response.text
    custom = response.json()["user"]
    assert quota(client, row, 9).status_code == 409
    assert custom["quota"]["source"] == "custom"
    assert login_member(client).json()["quota"] == {
        "limit": 1,
        "remaining": 1,
        "free_remaining": 1,
        "credit_balance": 0,
        "credit_reserved": 0,
        "credit_available": 0,
    }
    _, fields = submit(client, model_id)
    fields["request_id"] = "e92225b7-e166-4b23-9aa2-90a53acc7108"
    assert client.post("/api/jobs/", data=fields, headers=csrf(client)).status_code == 429
    login_admin(client)
    row = detail(client, row["id"])["user"]
    zero = quota(client, row, 0)
    assert zero.status_code == 200 and zero.json()["user"]["quota"]["remaining"] == 0
    row = zero.json()["user"]
    restored = quota(client, row, None)
    assert restored.status_code == 200 and restored.json()["user"]["quota"]["remaining"] == 49
    assert client.get(f"{API}/users/?quota=custom").json()["total"] == 0
    assert policy(client, 50, 0).status_code == 200
    assert login_member(client).json()["quota"]["remaining"] == 49
    assert client.post("/api/jobs/", data=fields, headers=csrf(client)).status_code == 429
    with client.app.state.session_factory() as db:
        assert all(usage.reserved == 1 for usage in db.scalars(select(DailyUsage)))


def test_ban_releases_queued_once_and_worker_refreshes_stale_user(client, monkeypatch):
    model_id = model(client)
    row, old_cookie = member(client)
    login_member(client)
    first, _ = submit(client, model_id)
    second, _ = submit(client, model_id)
    factory = client.app.state.session_factory
    with factory() as db:
        claimed = execution.claim_job(db)
        assert claimed.user.is_active
    login_admin(client)
    before = detail(client, row["id"])
    assert before["tasks"] == {"queued": 1, "running": 1}
    body = {"expected_version": before["user"]["version"], "is_active": False, "reason": "测试封禁"}
    ban = client.put(f"{API}/users/{row['id']}/status/", json=body, headers=csrf(client))
    assert ban.status_code == 200, ban.text
    body["expected_version"] = ban.json()["user"]["version"]
    assert (
        client.put(f"{API}/users/{row['id']}/status/", json=body, headers=csrf(client)).status_code
        == 200
    )
    with factory() as db:
        assert [usage.reserved for usage in db.scalars(select(DailyUsage))] == [1, 1]
        assert db.get(Job, UUID(second["id"])).status == Job.Status.FAILED

    def forbidden(*args, **kwargs):
        raise AssertionError("封禁后的已领取任务不得访问上游")

    monkeypatch.setattr(execution, "generate_images", forbidden)
    execution._process_job(factory, client.app.state.settings, claimed)
    with factory() as db:
        assert db.get(Job, UUID(first["id"])).status == Job.Status.FAILED
        assert all(usage.reserved == 0 for usage in db.scalars(select(DailyUsage)))
        assert len(list(db.scalars(select(AdminEvent).where(AdminEvent.action == "user.ban")))) == 1
    assert login_member(client).status_code == 401
    login_admin(client)
    info = detail(client, row["id"])
    result = client.put(
        f"{API}/users/{row['id']}/status/",
        headers=csrf(client),
        json={"expected_version": info["user"]["version"], "is_active": True},
    )
    assert result.status_code == 200
    assert client.get("/api/session/", headers={"Cookie": old_cookie}).json()["user"] is None
    assert login_member(client).status_code == 200


def test_inflight_upstream_result_still_settles_after_ban(client, monkeypatch):
    model_id = model(client)
    row, _ = member(client)
    login_member(client)
    created, _ = submit(client, model_id)
    login_admin(client)

    def generate(*args, **kwargs):
        info = detail(client, row["id"])
        result = client.put(
            f"{API}/users/{row['id']}/status/",
            json={
                "expected_version": info["user"]["version"],
                "is_active": False,
                "reason": "上游执行期间封禁",
            },
            headers=csrf(client),
        )
        assert result.status_code == 200
        return [GeneratedImage(b"offline-test-result", "image/png", "png")]

    monkeypatch.setattr(execution, "generate_images", generate)
    assert execution.process_next_job(client.app.state.session_factory, client.app.state.settings)
    with client.app.state.session_factory() as db:
        assert db.get(Job, UUID(created["id"])).status == Job.Status.SUCCEEDED
        assert [(usage.used, usage.reserved) for usage in db.scalars(select(DailyUsage))] == [
            (1, 0),
            (1, 0),
        ]


def test_policy_preview_conflicts_after_override_or_registration_and_audits_changes(client):
    row, _ = member(client)
    values = {"daily_user_limit": 10, "daily_site_limit": 100}
    preview = client.post(f"{API}/policy/preview/", json=values, headers=csrf(client)).json()
    assert preview["following_users"] == 1
    assert quota(client, row, 70).status_code == 200
    stale = client.put(
        f"{API}/policy/",
        json={**values, "preview_token": preview["preview_token"]},
        headers=csrf(client),
    )
    assert stale.status_code == 409
    preview = client.post(f"{API}/policy/preview/", json=values, headers=csrf(client)).json()
    assert preview["custom_users"] == 1
    register_member(client, "new-after-preview")
    login_admin(client)
    assert (
        client.put(
            f"{API}/policy/",
            json={**values, "preview_token": preview["preview_token"]},
            headers=csrf(client),
        ).status_code
        == 409
    )
    saved = policy(client, 10, 100)
    assert saved.status_code == 200
    assert saved.json()["following_users"] == 1 and saved.json()["custom_users"] == 1
    assert {event["action"] for event in saved.json()["events"]} == {
        "quota.update",
        "policy.update",
    }
    assert detail(client, row["id"])["user"]["quota"]["limit"] == 70
    assert client.put(f"{API}/policy/", json=values, headers=csrf(client)).status_code == 422
    assert (
        client.post(
            f"{API}/users/{row['id']}/reset-password/", json={"expected_version": 2}
        ).status_code
        == 403
    )


def test_user_task_filter_is_exact_and_quota_survives_task_removal(client):
    model_id = model(client)
    row, _ = member(client)
    login_member(client)
    submit(client, model_id)
    register_member(client, "managed-member-extra")
    submit(client, model_id)
    login_admin(client)
    page = client.get(f"{API}/jobs/?user_id={row['id']}").json()
    assert page["total"] == 1 and page["items"][0]["username"] == "managed-member"
    with client.app.state.session_factory.begin() as db:
        for job in db.scalars(select(Job)):
            db.delete(job)
    summary = client.get(f"{API}/policy/overview/").json()
    assert summary["usage"]["reserved"] == 2


def test_revision_ten_upgrade_preserves_accounts_and_usage(client):
    row, _ = member(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        password_hash = db.get(User, row["id"]).password_hash
        db.add(DailyUsage(date=quota_today(), scope="site", used=3, reserved=0))
        engine = db.get_bind()
    with engine.begin() as connection:
        AdminEvent.__table__.drop(connection)
        UserQuotaOverride.__table__.drop(connection)
        for column in ("last_login_at", "must_change_password", "ban_reason", "management_version"):
            connection.exec_driver_sql(f"ALTER TABLE users DROP COLUMN {column}")
        connection.exec_driver_sql("ALTER TABLE studio_policy DROP COLUMN version")
        connection.exec_driver_sql("UPDATE studio_schema_revision SET version=10 WHERE id=1")
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        user = db.get(User, row["id"])
        assert user.password_hash == password_hash and user.is_active
        assert not user.must_change_password and user.last_login_at is None
        assert db.get(StudioPolicy, 1).version == 1
        assert db.scalar(select(DailyUsage.used).where(DailyUsage.scope == "site")) == 3
    assert SCHEMA_VERSION == 13
