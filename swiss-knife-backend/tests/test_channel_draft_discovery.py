"""草稿目录读取的隔离测试：不创建渠道、密钥不回显、变更来源不得复用旧凭据。"""

from support import ADMIN_API, CHANNEL_DATA, create_channel, csrf, login_admin


def catalog_stub(calls):
    """离线记录连接参数，返回一个候选，不触发真实或付费请求。"""

    def discover(base_url, api_key, protocol):
        calls.append((base_url, api_key, protocol))
        return {
            "models": [{"upstream_model": "image-test", "image_candidate": True}],
            "source": "remote",
            "notice": "已读取目录，生图权限需另行确认。",
        }

    return discover


def test_new_channel_can_discover_without_being_saved(client, monkeypatch):
    path = f"{ADMIN_API}/channels/discover/"
    payload = {
        "protocol": "openai",
        "base_url": "https://draft.example/v1",
        "api_key": "draft-secret",
    }
    assert client.post(path, json=payload).status_code == 401
    login_admin(client)
    calls = []
    monkeypatch.setattr("app.admin.services.channels.discover_catalog", catalog_stub(calls))
    response = client.post(path, json=payload, headers=csrf(client))
    assert response.status_code == 200, response.text
    assert calls == [(payload["base_url"], payload["api_key"], "openai")]
    assert response.json()["models"][0]["configured"] is False
    assert "draft-secret" not in response.text
    assert client.get(f"{ADMIN_API}/channels/").json() == []
    assert client.get(f"{ADMIN_API}/models/").json() == []
    payload["api_key"] = ""
    assert client.post(path, json=payload, headers=csrf(client)).status_code == 422
    assert len(calls) == 1


def test_saved_key_is_only_reused_for_same_protocol_and_origin(client, monkeypatch):
    login_admin(client)
    channel = create_channel(client)
    path = f"{ADMIN_API}/channels/discover/"
    payload = {
        "channel_id": channel["id"],
        "protocol": "openai",
        "base_url": CHANNEL_DATA["base_url"],
        "api_key": "",
    }
    calls = []
    monkeypatch.setattr("app.admin.services.channels.discover_catalog", catalog_stub(calls))
    assert client.post(path, json=payload, headers=csrf(client)).status_code == 200
    assert calls[0][1] == "test-private-key"
    for change in (
        {"base_url": "https://other.example/v1"},
        {"protocol": "gemini"},
        {"base_url": "http://images.example.test/v1"},
    ):
        response = client.post(path, json={**payload, **change}, headers=csrf(client))
        assert response.status_code == 422
    assert len(calls) == 1
    replacement = {**payload, "base_url": "https://other.example/v1", "api_key": "temporary-secret"}
    assert client.post(path, json=replacement, headers=csrf(client)).status_code == 200
    assert calls[-1][1] == "temporary-secret"
    # 预览草稿不能覆盖已有地址或密钥。
    assert client.get(f"{ADMIN_API}/channels/").json()[0]["base_url"] == CHANNEL_DATA[
        "base_url"
    ].rstrip("/")
    assert client.post(path, json=payload, headers=csrf(client)).status_code == 200
    assert calls[-1][1] == "test-private-key"


def test_removed_protocol_is_rejected_at_write_and_preview(client):
    login_admin(client)
    payload = {**CHANNEL_DATA, "protocol": "qwen_image"}
    assert (
        client.post(f"{ADMIN_API}/channels/", json=payload, headers=csrf(client)).status_code == 422
    )
    payload = {"protocol": "qwen_image", "base_url": CHANNEL_DATA["base_url"], "api_key": "unused"}
    assert (
        client.post(
            f"{ADMIN_API}/channels/discover/", json=payload, headers=csrf(client)
        ).status_code
        == 422
    )


def test_failed_draft_catalog_does_not_leave_configuration(client, monkeypatch):
    """目录请求失败和CSRF失败均不能产生半完成渠道或模型。"""
    from app.providers.catalog import CatalogError

    login_admin(client)
    path = f"{ADMIN_API}/channels/discover/"
    payload = {
        "protocol": "gemini",
        "base_url": "https://draft.example/v1beta",
        "api_key": "temporary-secret",
    }

    def fail(*_):
        raise CatalogError("无法读取渠道模型目录，请检查地址和网络。")

    monkeypatch.setattr("app.admin.services.channels.discover_catalog", fail)
    assert client.post(path, json=payload).status_code == 403
    response = client.post(path, json=payload, headers=csrf(client))
    assert response.status_code == 502 and "temporary-secret" not in response.text
    assert client.get(f"{ADMIN_API}/channels/").json() == []
    assert client.get(f"{ADMIN_API}/models/").json() == []
