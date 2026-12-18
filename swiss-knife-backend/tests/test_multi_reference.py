"""有序多图贯穿真实表单、持久化、Worker与厂商协议；所有上游均为离线替身。"""

import base64
import hashlib
import json
from datetime import timedelta
from email import message_from_bytes, policy
from io import BytesIO
from uuid import UUID, uuid4

import httpx2 as httpx
import pytest
from PIL import Image
from sqlalchemy import func, select
from support import configure_routes, csrf, login_admin, register_member

from app.generation.execution import clean_storage, process_next_job
from app.media.files import reference_paths
from app.persistence.database import utc_now
from app.persistence.models import Channel, Job
from app.providers import (
    GeneratedImage,
    ProviderError,
    ProviderUncertain,
    ReferenceImage,
    generate_images,
)


def png(color="blue"):
    """产生内容不同的有效静态图，验证顺序与摘要而非仅核对计数。"""
    output = BytesIO()
    Image.new("RGB", (12, 8), color).save(output, "PNG")
    return output.getvalue()


def setup(client, protocol="openai"):
    """配置可离线执行的模型，返回最初模型ID与真实表单字段。"""
    login_admin(client)
    routes = configure_routes(client, client.app.state.settings)
    if protocol != "openai":
        with client.app.state.session_factory.begin() as db:
            for row in db.scalars(select(Channel)):
                row.protocol = protocol
    return {
        "model": routes[0][1],
        "request_id": str(uuid4()),
        "prompt": "人物与场景组合",
        "size": "1024x1024",
        "count": 1,
    }


def post(client, fields, data, legacy=False):
    return client.post(
        "/api/jobs/",
        data=fields,
        headers=csrf(client),
        files=[
            ("reference" if legacy else "references", (f"{i}.png", image, "image/png"))
            for i, image in enumerate(data)
        ],
    )


def test_real_multipart_is_ordered_idempotent_and_private(client):
    fields = setup(client)
    images = [png(), png("red")]
    first = post(client, fields, images)
    assert first.status_code == 202, first.text
    assert first.json()["reference_count"] == 2 and first.json()["has_reference"]
    assert "digest" not in first.text and "reference_images" not in first.text
    repeated = post(client, fields, images)
    assert repeated.status_code == 200 and repeated.json()["id"] == first.json()["id"]
    assert post(client, fields, images[::-1]).status_code == 409
    assert post(client, fields, [images[0], png("green")]).status_code == 409
    with client.app.state.session_factory() as db:
        job = db.get(Job, UUID(first.json()["id"]))
        assert [entry["digest"] for entry in job.reference_images] == [
            hashlib.sha256(image).hexdigest() for image in images
        ]
        paths = reference_paths(client.app.state.settings.media_root, job)
        assert [path.read_bytes() for path in paths] == images
        assert all(path.stat().st_mode & 0o077 == 0 for path in paths)
        assert db.scalar(select(func.count()).select_from(Job)) == 1
    assert register_member(client, "other-reference-user").status_code == 201
    assert client.get(f"/api/jobs/{first.json()['id']}/").status_code == 404
    assert client.get("/api/jobs/").json()["items"] == []


def test_legacy_single_reference_and_old_metadata_remain_compatible(client, monkeypatch):
    fields = setup(client)
    data = png()
    response = post(client, fields, [data], legacy=True)
    assert response.status_code == 202 and response.json()["reference_count"] == 1
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        job = db.get(Job, UUID(response.json()["id"]))
        assert job.reference_digest == hashlib.sha256(data).hexdigest()
        job.reference_images = []  # 已有schema5记录只有旧单图字段。
    assert post(client, fields, [data]).status_code == 200
    calls = []

    def generate(*args, **kwargs):
        calls.append(kwargs)
        assert kwargs["reference"].data == data
        return [GeneratedImage(data, "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    assert process_next_job(factory, settings)
    assert len(calls) == 1
    assert [path.read_bytes() for path in settings.media_root.glob("jobs/*/reference*")] == [data]
    assert client.get(f"/api/jobs/{response.json()['id']}/").json()["reference_count"] == 1


@pytest.mark.parametrize(
    "failure,status",
    [(None, "succeeded"), (ProviderError, "failed"), (ProviderUncertain, "failed")],
)
def test_worker_reads_all_images_and_keeps_inputs_until_expiry(
    client, monkeypatch, failure, status
):
    fields = setup(client)
    images = [png(), png("red"), png("green")]
    queued = post(client, fields, images).json()
    calls = []

    def generate(*args, **kwargs):
        calls.append(kwargs)
        assert [image.data for image in kwargs["references"]] == images
        if failure:
            raise failure("离线测试")
        return [GeneratedImage(images[0], "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    assert not process_next_job(factory, settings) and len(calls) == 1
    saved = list(settings.media_root.glob("jobs/*/reference*"))
    assert len(saved) == len(images)
    result = client.get(f"/api/jobs/{queued['id']}/").json()
    assert result["status"] == status and result["reference_count"] == 3
    if failure is None:
        published = client.post(
            f"/api/admin/jobs/{queued['id']}/template/",
            headers=csrf(client),
            json={
                "name": "实际任务转存",
                "category": "测试",
                "prompt": result["prompt"],
            },
        )
        assert published.status_code == 200, published.text
        template_id = published.json()["id"]
    with factory.begin() as db:
        db.get(Job, UUID(queued["id"])).expires_at = utc_now() - timedelta(seconds=1)
    clean_storage(factory, settings)
    assert client.get(f"/api/jobs/{queued['id']}/").status_code == 404
    assert not (settings.media_root / "jobs" / queued["id"]).exists()
    if failure is None:
        item = client.get(f"/api/library/items/admin-template:{template_id}/").json()
        assert [client.get(image["url"]).content for image in item["reference_images"]] == images


def test_reference_limits_validate_before_saving_or_reserving(client, monkeypatch):
    fields = setup(client)
    image = png()
    assert post(client, fields, [image] * 9).status_code == 400
    assert post(client, fields, [b"not an image"]).status_code == 400
    assert post(client, fields, [b"x" * (10 * 1024 * 1024 + 1)]).status_code == 400
    monkeypatch.setattr("app.generation.routes.MAX_REFERENCE_BYTES", len(image) + 1)
    assert post(client, fields, [image, image]).status_code == 400
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 0
    assert not list(client.app.state.settings.media_root.glob("jobs/*/reference*"))


def test_gemini_reference_limit_is_advertised_and_rejects_excess_before_worker(client):
    fields = setup(client, "gemini")
    model = client.get("/api/models/").json()[0]
    assert model["max_references"] == 8
    assert all(variant["max_references"] == 8 for variant in model["variants"])
    result = post(client, fields, [png()] * 9)
    assert result.status_code == 400


def test_partial_reference_write_failure_rolls_back_all_images_and_job(client, monkeypatch):
    fields = setup(client)
    from app.generation import submission

    original = submission.write_private_file
    calls = []

    def fail_second(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        original(path, data)

    monkeypatch.setattr(submission, "write_private_file", fail_second)
    with pytest.raises(OSError, match="disk full"):
        post(client, fields, [png(), png("red")])
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 0
    assert not list(client.app.state.settings.media_root.glob("jobs/*/reference*"))


def test_stale_worker_fails_and_preserves_references_for_manual_retry(client):
    fields = setup(client)
    queued = post(client, fields, [png(), png("red")]).json()
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        job = db.get(Job, UUID(queued["id"]))
        job.status = "running"
        job.started_at = utc_now() - timedelta(hours=1)
    clean_storage(factory, settings)
    assert len(list(settings.media_root.glob("jobs/*/reference*"))) == 2
    assert client.get(f"/api/jobs/{queued['id']}/").json()["status"] == "failed"


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_provider_wire_keeps_all_images_in_order(monkeypatch, protocol):
    images = [png(), png("red")]
    encoded = [base64.b64encode(image).decode("ascii") for image in images]
    calls = []

    def handler(request):
        calls.append(request)
        if protocol == "openai":
            assert request.url.path == "/v1/images/edits"
            message = message_from_bytes(
                b"Content-Type: "
                + request.headers["content-type"].encode()
                + b"\r\n\r\n"
                + request.content,
                policy=policy.default,
            )
            files = [part for part in message.iter_parts() if part.get_filename()]
            assert [part.get_param("name", header="content-disposition") for part in files] == [
                "image[]"
            ] * 2
            assert [part.get_filename() for part in files] == ["0.png", "1.png"]
            assert [part.get_payload(decode=True) for part in files] == images
            body = {"data": [{"b64_json": encoded[0]}]}
        elif protocol == "gemini":
            assert request.headers["x-goog-api-key"] == "test-key"
            assert "authorization" not in request.headers
            parts = json.loads(request.content)["contents"][0]["parts"]
            # Google官方SDK将bytes编码为URL-safe Base64；验证真实图片字节与顺序。
            assert [
                base64.urlsafe_b64decode(part["inlineData"]["data"]) for part in parts[1:]
            ] == images
            body = {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"inlineData": {"mimeType": "image/png", "data": encoded[0]}}]
                        }
                    }
                ]
            }
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(body).encode()))

    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: httpx.MockTransport(handler),
    )
    result = generate_images(
        protocol,
        base_url="https://test.example/v1",
        api_key="test-key",
        model="test-image",
        prompt="融合参考",
        size="1024x1024",
        references=[
            ReferenceImage(image, f"dir/{i}.png", "image/png") for i, image in enumerate(images)
        ],
    )
    assert len(result) == 1 and len(calls) == 1


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_adapter_never_silently_discards_excess_references(protocol):
    image = ReferenceImage(png(), "input.png", "image/png")
    limit = 16 if protocol == "openai" else 8
    with pytest.raises(ProviderError, match=f"最多支持 {limit} 张参考图"):
        generate_images(
            protocol,
            base_url="https://unused.example/v1",
            api_key="test-key",
            model="test",
            prompt="x",
            size="1024x1024",
            references=[image] * (limit + 1),
        )
