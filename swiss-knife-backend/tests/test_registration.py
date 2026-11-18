"""注册安全契约：真实验证码校验、短时效、消费、浏览器绑定与并发重放。"""

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from threading import Barrier
from uuid import UUID

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, update
from support import csrf, registration_payload

from app.auth.challenges import CaptchaChallenge
from app.persistence.database import utc_now
from app.persistence.models import AuthAttempt, User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database, schema_revision


def register(client, payload):
    return client.post("/api/register/", headers=csrf(client), json=payload)


def test_registration_requires_confirmation_and_captcha_and_returns_real_image(client):
    client.get("/api/session/")
    incomplete = register(client, {"username": "incomplete", "password": "member-password"})
    assert incomplete.status_code == 422
    payload = registration_payload(client)
    challenge = client.get("/api/register/captcha/").json()
    assert set(challenge) == {"id", "image", "expires_at"}
    assert challenge["image"].startswith("data:image/png;base64,")
    with Image.open(BytesIO(base64.b64decode(challenge["image"].partition(",")[2]))) as image:
        assert image.format == "PNG" and image.size == (220, 76)
    with client.app.state.session_factory() as db:
        row = db.get(CaptchaChallenge, UUID(challenge["id"]))
        assert len(row.answer_digest) == 64 and row.answer_digest != payload["captcha_answer"]
        assert row.expires_at > utc_now()


def test_confirmation_mismatch_is_rejected_before_consuming_challenge(client):
    payload = registration_payload(client, password_confirmation="a-different-password")
    result = register(client, payload)
    assert result.status_code == 400 and "两次" in result.json()["error"]
    payload["password_confirmation"] = payload["password"]
    payload["captcha_answer"] = " q7m4k "
    result = register(client, payload)
    assert result.status_code == 201
    assert result.json()["user"] == {"username": "new-member", "is_superuser": False}
    assert register(client, payload).status_code in (400, 403)


def test_wrong_answer_consumes_challenge_and_refresh_revokes_old_image(client):
    payload = registration_payload(client)
    payload["captcha_answer"] = "WRONG"
    assert register(client, payload).status_code == 400
    payload["captcha_answer"] = "Q7M4K"
    assert register(client, payload).status_code == 400
    old = registration_payload(client)
    current = registration_payload(client)
    assert old["captcha_id"] != current["captcha_id"]
    assert register(client, old).status_code == 400
    assert register(client, current).status_code == 201


def test_expired_challenge_is_deleted_and_cannot_create_account(client):
    payload = registration_payload(client)
    with client.app.state.session_factory.begin() as db:
        db.get(CaptchaChallenge, UUID(payload["captcha_id"])).expires_at = utc_now() - timedelta(
            seconds=1
        )
    response = register(client, payload)
    assert response.status_code == 400 and "失效" in response.json()["error"]
    with client.app.state.session_factory() as db:
        assert db.get(CaptchaChallenge, UUID(payload["captcha_id"])) is None
        assert db.scalar(select(User).where(User.username_key == payload["username"])) is None


def test_challenge_is_bound_to_issuing_browser(client):
    payload = registration_payload(client)
    with TestClient(client.app) as other:
        other.get("/api/session/")
        assert register(other, payload).status_code == 400
    assert register(client, payload).status_code == 201


def test_captcha_issuance_and_registration_attempts_are_rate_limited(client):
    payload = registration_payload(client)
    for _ in range(9):
        assert register(client, {**payload, "password_confirmation": "mismatch"}).status_code == 400
    assert register(client, {**payload, "password_confirmation": "mismatch"}).status_code == 400
    assert register(client, payload).status_code == 429
    # 发放窗口独立，不能通过刷新绕过注册窗口，也不能无限制索取图形。
    for _ in range(29):
        assert client.get("/api/register/captcha/").status_code == 200
    assert client.get("/api/register/captcha/").status_code == 429
    with client.app.state.session_factory() as db:
        assert all(len(row.key) == 64 for row in db.scalars(select(AuthAttempt)))


def test_new_issue_reclaims_expired_challenges(client):
    payload = registration_payload(client)
    with client.app.state.session_factory.begin() as db:
        db.get(CaptchaChallenge, UUID(payload["captcha_id"])).expires_at = utc_now() - timedelta(
            minutes=1
        )
    registration_payload(client)
    with client.app.state.session_factory() as db:
        rows = list(db.scalars(select(CaptchaChallenge)))
        assert len(rows) == 1 and str(rows[0].id) != payload["captcha_id"]


def test_same_challenge_has_only_one_winner_under_concurrent_registration(client):
    payload = registration_payload(client)
    headers = csrf(client)
    requests = [
        client.build_request(
            "POST",
            "/api/register/",
            headers=headers,
            json={**payload, "username": f"concurrent-{index}"},
        )
        for index in range(2)
    ]
    barrier = Barrier(2)

    def send(request):
        barrier.wait()
        return client.send(request).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(send, requests))
    assert sorted(results) == [201, 400]
    with client.app.state.session_factory() as db:
        assert (
            len(list(db.scalars(select(User).where(User.username_key.like("concurrent-%"))))) == 1
        )


def test_schema_four_upgrade_adds_captcha_without_changing_accounts(client):
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        before = [(row.id, row.username, row.password_hash) for row in db.scalars(select(User))]
        db.execute(update(schema_revision).values(version=4))
    engine = factory.kw["bind"]
    CaptchaChallenge.__table__.drop(engine)
    bootstrap_database(engine, settings)
    with factory() as db:
        assert db.scalar(select(schema_revision.c.version)) == SCHEMA_VERSION == 6
        assert [
            (row.id, row.username, row.password_hash) for row in db.scalars(select(User))
        ] == before
        assert list(db.scalars(select(CaptchaChallenge))) == []
