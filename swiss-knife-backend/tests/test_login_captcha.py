"""真实登录HTTP入口必须验证用途隔离、短时且只能消费一次的图形挑战。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from support import ADMIN, csrf, login_payload, register_member, registration_payload

from app.auth.challenges import CHALLENGE_COOKIES, CaptchaChallenge
from app.persistence.database import utc_now


def sign_in(client, purpose, payload):
    return client.post(f"/api/{purpose}/", json=payload, headers=csrf(client))


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_all_login_http_endpoints_require_captcha_fields(client, purpose):
    client.get("/api/session/")
    for payload in [ADMIN, {**ADMIN, "captcha_id": "invalid", "captcha_answer": ""}]:
        assert sign_in(client, purpose, payload).status_code == 422
    assert "sessionid" not in client.cookies


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_wrong_code_and_wrong_password_both_consume_login_challenge(client, purpose):
    payload = login_payload(client, purpose)
    assert sign_in(client, purpose, {**payload, "captcha_answer": "WRONG"}).status_code == 400
    assert sign_in(client, purpose, payload).status_code == 400
    payload = login_payload(client, purpose, password="incorrect-password")
    assert sign_in(client, purpose, payload).status_code == 401
    assert sign_in(client, purpose, {**payload, "password": ADMIN["password"]}).status_code == 400
    with client.app.state.session_factory() as db:
        assert db.get(CaptchaChallenge, UUID(payload["captcha_id"])) is None
    payload = login_payload(client, purpose, captcha_answer=" q7m4k ")
    assert sign_in(client, purpose, payload).status_code == 200
    assert sign_in(client, purpose, payload).status_code == 400


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_expired_login_challenge_cannot_authenticate_and_refresh_revokes_previous(client, purpose):
    payload = login_payload(client, purpose)
    with client.app.state.session_factory.begin() as db:
        db.get(CaptchaChallenge, UUID(payload["captcha_id"])).expires_at = utc_now() - timedelta(
            seconds=1
        )
    result = sign_in(client, purpose, payload)
    assert result.status_code == 400 and "失效" in result.json()["error"]
    old = login_payload(client, purpose)
    current = login_payload(client, purpose)
    assert sign_in(client, purpose, old).status_code == 400
    assert sign_in(client, purpose, current).status_code == 200


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_login_challenge_is_browser_bound(client, purpose):
    payload = login_payload(client, purpose)
    with TestClient(client.app) as other:
        other.get("/api/session/")
        assert sign_in(other, purpose, payload).status_code == 400
    assert sign_in(client, purpose, payload).status_code == 200


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_login_challenge_is_source_bound_and_not_cacheable(client, purpose):
    client.app.state.settings.trust_proxy = True
    payload = login_payload(client, purpose)
    response = client.post(
        f"/api/{purpose}/",
        json=payload,
        headers={**csrf(client), "X-Real-IP": "198.51.100.17"},
    )
    assert response.status_code == 400
    assert sign_in(client, purpose, payload).status_code == 200
    challenge = client.get(f"/api/{purpose}/captcha/")
    assert "no-store" in challenge.headers["Cache-Control"].split(", ")
    cookie = challenge.headers["set-cookie"]
    assert f"Path=/api/{purpose}" in cookie and "HttpOnly" in cookie
    assert "Max-Age=180" in cookie and "SameSite=lax" in cookie
    remaining = datetime.fromisoformat(challenge.json()["expires_at"]) - utc_now()
    assert timedelta(seconds=175) < remaining <= timedelta(minutes=3)


@pytest.mark.parametrize("source", ["register", "login", "admin/login"])
def test_challenge_purpose_is_signed_even_if_nonce_is_copied(client, source):
    payload = (
        registration_payload(client, **ADMIN)
        if source == "register"
        else login_payload(client, source)
    )
    source_nonce = next(
        cookie.value for cookie in client.cookies.jar if cookie.name == CHALLENGE_COOKIES[source]
    )
    # 模拟持有其他用途Cookie的人手工复制令牌；签名绑定仍拒绝跨用途提交。
    for target in {"login", "admin/login", "register"} - {source}:
        client.cookies.set(CHALLENGE_COOKIES[target], source_nonce, path=f"/api/{target}")
        candidate = {**payload, "password_confirmation": ADMIN["password"]}
        result = client.post(f"/api/{target}/", json=candidate, headers=csrf(client))
        assert result.status_code == 400
    if source != "register":
        assert sign_in(client, source, payload).status_code == 200


def test_ordinary_member_can_login_but_admin_denial_consumes_its_challenge(client):
    member = {"username": "ordinary-member", "password": "ordinary-member-password"}
    assert register_member(client, **member).status_code == 201
    token = client.cookies["sessionid"]
    payload = login_payload(client, "admin/login", **member)
    assert sign_in(client, "admin/login", payload).status_code == 403
    assert client.cookies["sessionid"] == token
    assert sign_in(client, "admin/login", payload).status_code == 400
    assert sign_in(client, "login", login_payload(client, **member)).status_code == 200


def test_login_issuance_and_shared_login_attempt_window_are_limited(client):
    payload = login_payload(client)
    for index in range(30):
        target = "login" if index % 2 == 0 else "admin/login"
        assert sign_in(client, target, {**payload, "captcha_answer": "WRONG"}).status_code == 400
    assert sign_in(client, "admin/login", payload).status_code == 429
    for _ in range(29):
        assert client.get("/api/login/captcha/").status_code == 200
    assert client.get("/api/login/captcha/").status_code == 429
    # 其他用途的发放窗口与普通登录隔离，不影响注册功能。
    assert client.get("/api/admin/login/captcha/").status_code == 200
    assert client.get("/api/register/captcha/").status_code == 200


@pytest.mark.parametrize("purpose", ["login", "admin/login"])
def test_concurrent_login_challenge_allows_only_one_session_creation(client, purpose):
    payload = login_payload(client, purpose)
    requests = [
        client.build_request("POST", f"/api/{purpose}/", json=payload, headers=csrf(client))
        for _ in range(2)
    ]
    barrier = Barrier(2)

    def send(request):
        barrier.wait()
        return client.send(request).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(send, requests)) == [200, 400]
