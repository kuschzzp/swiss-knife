"""个人中心的身份隔离、文件补偿与密码会话轮换；不访问外部服务。"""

from io import BytesIO

from PIL import Image
from sqlalchemy import select
from support import ADMIN, csrf, login_admin, login_payload, register_member

from app.auth.sessions import SESSION_COOKIE, token_digest
from app.persistence.models import AuthSession, User
from app.persistence.schema import bootstrap_database


def picture():
    output = BytesIO()
    Image.new("RGB", (40, 20), "green").save(output, "PNG")
    return {"image": ("../../portrait.png", output.getvalue(), "image/png")}


def test_avatar_requires_identity_csrf_and_valid_image(client):
    assert client.get("/api/profile/avatar/not-a-file/").status_code == 401
    login_admin(client)
    endpoint = "/api/profile/avatar/"
    assert client.post(endpoint, files=picture()).status_code == 403
    assert (
        client.post(
            endpoint, files={"image": ("fake.png", b"not-image", "image/png")}, headers=csrf(client)
        ).status_code
        == 400
    )
    result = client.post(endpoint, files=picture(), headers=csrf(client))
    assert result.status_code == 200, result.text
    url = result.json()["user"]["avatar_url"]
    response = client.get(url)
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).size == (512, 512)
    assert response.headers["cache-control"] == "private, no-store"
    assert "avatar_image" not in result.json()["user"]
    root = client.app.state.settings.media_root
    files = list((root / "avatars").rglob("*.webp"))
    assert len(files) == 1
    # 同一应用重建数据库引导不会重置已有头像。
    bootstrap_database(client.app.state.session_factory.kw["bind"], client.app.state.settings)
    assert client.get("/api/session/").json()["user"]["avatar_url"] == url
    # 其他账号无法读取已知 URL。
    assert register_member(client, "avatar-viewer", "avatar-viewer-pass").status_code == 201
    assert client.get(url).status_code == 404
    login_admin(client)
    replaced = client.post(endpoint, files=picture(), headers=csrf(client))
    assert replaced.json()["user"]["avatar_url"] != url
    assert not files[0].exists() and client.get(url).status_code == 404
    assert client.delete(endpoint, headers=csrf(client)).status_code == 200
    assert "avatar_url" not in client.get("/api/session/").json()["user"]
    assert not list((root / "avatars").rglob("*.webp"))


def test_avatar_commit_failure_removes_new_file_and_keeps_previous(client, monkeypatch):
    import pytest
    from fastapi import UploadFile

    from app.auth.profile import replace_avatar

    login_admin(client)
    root = client.app.state.settings.media_root
    client.post("/api/profile/avatar/", files=picture(), headers=csrf(client))
    existing = list((root / "avatars").rglob("*.webp"))
    with client.app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.is_superuser.is_(True)))

        def fail():
            raise RuntimeError("isolated commit failure")

        monkeypatch.setattr(db, "commit", fail)
        with pytest.raises(RuntimeError):
            replace_avatar(db, user, root, UploadFile(BytesIO(picture()["image"][1])))
    assert list((root / "avatars").rglob("*.webp")) == existing


def test_password_validates_and_revokes_other_sessions(client):
    login_admin(client)
    endpoint = "/api/profile/password/"
    old_token = client.cookies[SESSION_COOKIE]
    body = {
        "current_password": ADMIN["password"],
        "new_password": "new-profile-password",
        "password_confirmation": "new-profile-password",
    }
    assert client.post(endpoint, json=body).status_code == 403
    assert (
        client.post(
            endpoint, json={**body, "current_password": "wrong"}, headers=csrf(client)
        ).status_code
        == 400
    )
    assert (
        client.post(
            endpoint, json={**body, "password_confirmation": "different"}, headers=csrf(client)
        ).status_code
        == 400
    )
    with client.app.state.session_factory.begin() as db:
        owner = db.scalar(select(User).where(User.is_superuser.is_(True)))
        current = db.get(AuthSession, token_digest(old_token))
        db.add(
            AuthSession(
                token_digest="other-device-test-digest",
                user_id=owner.id,
                expires_at=current.expires_at,
            )
        )
    result = client.post(endpoint, json=body, headers=csrf(client))
    assert result.status_code == 200, result.text
    assert client.cookies[SESSION_COOKIE] != old_token
    assert result.json()["user"]["username"] == ADMIN["username"]
    with client.app.state.session_factory() as db:
        assert db.get(AuthSession, token_digest(old_token)) is None
        assert db.get(AuthSession, "other-device-test-digest") is None
        assert len(list(db.scalars(select(AuthSession)))) == 1
    client.post("/api/logout/", json={}, headers=csrf(client))
    assert (
        client.post("/api/login/", json=login_payload(client), headers=csrf(client)).status_code
        == 401
    )
    response = client.post(
        "/api/login/",
        json=login_payload(client, password=body["new_password"]),
        headers=csrf(client),
    )
    assert response.status_code == 200
