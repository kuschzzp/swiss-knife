"""公共画图设置不受旧模型目录约束；真实协议边界仍保留。"""

import base64
import json
from io import BytesIO
from uuid import UUID, uuid4

import httpx2 as httpx
import pytest
from PIL import Image
from support import create_channel, csrf, login_admin, model_payload

from app.generation.execution import process_next_job
from app.persistence.models import Channel, Job


def configured_model(client):
    login_admin(client)
    channel = create_channel(client)
    response = client.post(
        "/api/admin/models/",
        headers=csrf(client),
        json=model_payload(channel["id"], supports_custom_size=True),
    )
    assert response.status_code == 201
    return channel["id"], response.json()["id"]


def fields(model_id, **overrides):
    return {
        "request_id": str(uuid4()),
        "model": model_id,
        "prompt": "保留用户的全部画图设置",
        "size": "864x1536",
        "count": 10,
        "quality": "high",
        "background": "transparent",
        **overrides,
    }


def test_openai_options_reach_wire_unchanged_with_restrictive_model_metadata(client, monkeypatch):
    """默认目录仅一张/方图/空质量背景选项，用户仍能直接生成十张/竖图/高质量/透明。"""
    _, model_id = configured_model(client)
    posted = fields(model_id)
    created = client.post("/api/jobs/", data=posted, headers=csrf(client))
    assert created.status_code == 202, created.text
    output = BytesIO()
    Image.new("RGBA", (8, 8), (0, 80, 255, 128)).save(output, "PNG")
    encoded = base64.b64encode(output.getvalue()).decode()
    calls = []

    def upstream(request):
        calls.append(request)
        assert request.url.path == "/v1/images/generations"
        payload = json.loads(request.content)
        assert payload.pop("safety_identifier").startswith("user_")
        assert payload == {
            "model": "image-a",
            "prompt": posted["prompt"],
            "size": "864x1536",
            "n": 10,
            "quality": "high",
            "background": "transparent",
            "output_format": "png",
        }
        return httpx.Response(200, json={"data": [{"b64_json": encoded}] * 10})

    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: httpx.MockTransport(upstream),
    )
    assert process_next_job(client.app.state.session_factory, client.app.state.settings)
    assert len(calls) == 1
    with client.app.state.session_factory() as db:
        job = db.get(Job, UUID(created.json()["id"]))
        assert (job.status, job.count, job.size, job.quality, job.background) == (
            "succeeded",
            10,
            "864x1536",
            "high",
            "transparent",
        )
        assert len(job.images) == 10


@pytest.mark.parametrize("size", ["invalid", "0x1024", "-1x1024", "1024x0", "auto/anything"])
def test_invalid_size_is_rejected_before_queueing(client, size):
    _, model_id = configured_model(client)
    response = client.post("/api/jobs/", data=fields(model_id, size=size), headers=csrf(client))
    assert response.status_code == 400 and "尺寸" in response.json()["error"]


def test_protocol_limit_is_explicit_instead_of_silently_splitting_requests(client):
    channel_id, model_id = configured_model(client)
    with client.app.state.session_factory.begin() as db:
        db.get(Channel, channel_id).protocol = "gemini"
    response = client.post(
        "/api/jobs/",
        data=fields(model_id, count=2, quality="auto", background="auto"),
        headers=csrf(client),
    )
    assert response.status_code == 400
    assert "该协议单次最多支持 1 张" in response.json()["error"]


def test_reference_restriction_is_not_removed_with_drawing_metadata(client):
    _, model_id = configured_model(client)
    output = BytesIO()
    Image.new("RGB", (8, 8)).save(output, "PNG")
    response = client.post(
        "/api/jobs/",
        data=fields(model_id),
        headers=csrf(client),
        files=[("references", ("reference.png", output.getvalue(), "image/png"))],
    )
    assert response.status_code == 400 and "不支持参考图" in response.json()["error"]
