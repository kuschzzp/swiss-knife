"""验证码开关走真实设置与认证接口，防止仅隐藏表单却未改变服务端规则。"""

from sqlalchemy import select
from support import ADMIN, csrf, login_admin

from app.persistence.models import SystemConfig
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database, schema_revision


def configure(client, **changes):
    config = client.get("/api/admin/system/").json()
    response = client.put(
        "/api/admin/system/",
        headers=csrf(client),
        json={
            "image_retention_days": config["image_retention_days"],
            "expected_version": config["version"],
            **changes,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_independent_switches_and_live_enforcement(client):
    login_admin(client)
    saved = configure(client, login_captcha_enabled=False)
    assert saved["register_captcha_enabled"] is True
    assert client.get("/api/session/").json()["settings"]["login_captcha_enabled"] is False
    client.post("/api/logout/", headers=csrf(client))
    for route in ("login", "admin/login"):
        response = client.post(f"/api/{route}/", headers=csrf(client), json=ADMIN)
        assert response.status_code == 200, response.text
    registration = {
        "username": "captcha-free",
        "password": "test-member-password",
        "password_confirmation": "test-member-password",
    }
    assert client.post("/api/register/", headers=csrf(client), json=registration).status_code == 422
    configure(client, login_captcha_enabled=True, register_captcha_enabled=False)
    client.post("/api/logout/", headers=csrf(client))
    for route in ("login", "admin/login"):
        assert client.post(f"/api/{route}/", headers=csrf(client), json=ADMIN).status_code == 422
    response = client.post("/api/register/", headers=csrf(client), json=registration)
    assert response.status_code == 201, response.text
    assert response.json()["user"]["is_superuser"] is False
    assert client.get("/api/admin/system/").status_code == 403


def test_disabled_captcha_preserves_credentials_csrf_and_admin_boundary(client):
    login_admin(client)
    configure(client, login_captcha_enabled=False, register_captcha_enabled=False)
    client.post("/api/logout/", headers=csrf(client))
    assert client.post("/api/login/", json=ADMIN).status_code == 403
    assert (
        client.post(
            "/api/login/", headers=csrf(client), json={**ADMIN, "password": "wrong"}
        ).status_code
        == 401
    )
    member = {
        "username": "member-no-captcha",
        "password": "test-member-password",
        "password_confirmation": "different",
    }
    assert client.post("/api/register/", headers=csrf(client), json=member).status_code == 400
    member["password_confirmation"] = member["password"]
    assert client.post("/api/register/", headers=csrf(client), json=member).status_code == 201
    client.post("/api/logout/", headers=csrf(client))
    assert client.post("/api/admin/login/", headers=csrf(client), json=member).status_code == 403


def test_switch_validation_and_omitted_fields_keep_existing_value(client):
    login_admin(client)
    saved = configure(client, login_captcha_enabled=False)
    assert configure(client)["login_captcha_enabled"] is False
    response = client.put(
        "/api/admin/system/",
        headers=csrf(client),
        json={
            "image_retention_days": 7,
            "expected_version": saved["version"],
            "login_captcha_enabled": "false",
        },
    )
    assert response.status_code == 422


def test_revision_fourteen_upgrade_keeps_config_and_is_idempotent(client):
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE system_config SET image_retention_days = 23, version = 6"
        )
        connection.exec_driver_sql("ALTER TABLE system_config DROP COLUMN login_captcha_enabled")
        connection.exec_driver_sql("ALTER TABLE system_config DROP COLUMN register_captcha_enabled")
        connection.exec_driver_sql("UPDATE studio_schema_revision SET version = 14 WHERE id = 1")
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        config = db.get(SystemConfig, 1)
        assert (config.image_retention_days, config.version) == (23, 6)
        assert config.login_captcha_enabled and config.register_captcha_enabled
        assert db.scalar(select(schema_revision.c.version)) == SCHEMA_VERSION
