"""跨测试模块使用的构造助手；只创建隔离测试数据，不提供pytest fixture。"""

import uuid
from unittest.mock import patch

from app.core.security import encrypt_key
from app.persistence.models import Channel, ImageModel

ADMIN = {"username": "studio-admin", "password": "test-admin-password"}
ADMIN_API = "/api/admin"
CHANNEL_DATA = {
    "name": "测试渠道",
    "base_url": "https://images.example.test/v1/",
    "protocol": "openai",
    "reference_field": "image[]",
    "enabled": True,
}


def csrf(client):
    """读取当前测试会话的CSRF令牌，用于真实HTTP写请求。"""
    return {"X-CSRFToken": client.cookies["csrftoken"]}


def login_admin(client):
    """登录隔离数据库里的测试管理员，并断言权限初始化成功。"""
    client.get("/api/session/")
    payload = login_payload(client, "admin/login", **ADMIN)
    response = client.post(f"{ADMIN_API}/login/", json=payload, headers=csrf(client))
    assert response.status_code == 200, response.text
    assert response.json()["user"]["is_superuser"]


def create_channel(client):
    """通过管理接口创建不连接真实上游的测试渠道。"""
    response = client.post(
        f"{ADMIN_API}/channels/",
        json={**CHANNEL_DATA, "api_key": "test-private-key"},
        headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


def model_payload(channel_id, name="image-a", **overrides):
    """构造有效模型输入，允许各契约测试只覆盖关注的能力字段。"""
    return {
        "channel_id": channel_id,
        "upstream_model": name,
        "name": name,
        "sizes": ["1024x1024"],
        "max_images": 1,
        "supports_reference": False,
        "enabled": True,
        "is_default": False,
        **overrides,
    }


def configure_routes(client, settings):
    """创建同上游模型的三个渠道，用于验证优先级、自然排序与能力匹配。"""
    with client.app.state.session_factory.begin() as db:
        channels = [
            Channel(
                name=name,
                priority=priority,
                base_url=f"https://{host}.example/v1",
                api_key_ciphertext=encrypt_key("test-key", settings.channel_key),
            )
            for name, priority, host in [
                ("channel10", 0, "ten"),
                ("channel2", 0, "two"),
                ("premium", 9, "premium"),
            ]
        ]
        db.add_all(channels)
        db.flush()
        models = [
            ImageModel(
                channel_id=channel.id,
                name="Common image",
                upstream_model="image-a",
                sizes=["1024x1024"],
                max_images=2,
                supports_reference=True,
            )
            for channel in channels
        ]
        db.add_all(models)
        db.flush()
        return [(channel.id, model.id) for channel, model in zip(channels, models)]


def submit(client, model, **overrides):
    """通过公开接口提交隔离任务，返回响应和原字段供幂等重试。"""
    fields = {
        "request_id": str(uuid.uuid4()),
        "model": model,
        "prompt": "测试画面",
        "size": "1024x1024",
        "count": 1,
        **overrides,
    }
    response = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert response.status_code in {200, 202}, response.text
    return response.json(), fields


def login_payload(
    client, purpose="login", username="studio-admin", password="test-admin-password", **changes
):
    """测试显式签发真实登录挑战；固定图片答案不改变生产认证校验。"""
    client.get("/api/session/")
    with patch("app.auth.challenges.generate_answer", return_value="Q7M4K"):
        challenge = client.get(f"/api/{purpose}/captcha/")
    assert challenge.status_code == 200, challenge.text
    return {
        "username": username,
        "password": password,
        "captcha_id": challenge.json()["id"],
        "captcha_answer": "Q7M4K",
        **changes,
    }


def registration_payload(client, username="new-member", password="test-member-password", **changes):
    """显式获取真实挑战；只在测试发放时固定随机答案，不绕过服务端消费路径。"""
    client.get("/api/session/")
    with patch("app.auth.challenges.generate_answer", return_value="Q7M4K"):
        challenge = client.get("/api/register/captcha/")
    assert challenge.status_code == 200, challenge.text
    return {
        "username": username,
        "password": password,
        "password_confirmation": password,
        "captcha_id": challenge.json()["id"],
        "captcha_answer": "Q7M4K",
        **changes,
    }


def register_member(client, username, password="test-member-password"):
    """通过公开注册契约创建测试账号，保留状态码给各调用用例断言。"""
    payload = registration_payload(client, username, password)
    return client.post("/api/register/", json=payload, headers=csrf(client))
