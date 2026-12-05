"""OpenAI Images 高级参数：能力声明、协议边界、wire 映射与结果快照。"""

import uuid
from io import BytesIO

import pytest
from PIL import Image
from support import create_channel, csrf, login_admin, model_payload

from app.generation.execution import process_next_job
from app.persistence.models import Job
from app.providers import GeneratedImage, GenerationResult

ADVANCED = {
    "supports_reference": True,
    "max_references": 16,
    "sizes": ["1024x1024", "1536x1024"],
    "output_formats": ["png", "webp", "jpeg"],
    "supports_output_compression": True,
    "complexity_options": ["low", "medium", "high"],
    "moderation_options": ["auto", "low"],
    "supports_input_fidelity": True,
    "supports_mask": True,
    "supports_markup": True,
}


def png(size=(8, 8), *, alpha=False) -> bytes:
    """生成可完整解码的静态 PNG；遮罩和标记图需要 RGBA 数据。"""
    output = BytesIO()
    Image.new("RGBA" if alpha else "RGB", size, (0, 80, 255, 128) if alpha else "blue").save(
        output, "PNG"
    )
    return output.getvalue()


def configured_model(client, **overrides) -> int:
    """创建一条可离线执行的模型配置，默认具备全部高级能力。"""
    login_admin(client)
    channel = create_channel(client)
    body = model_payload(channel["id"], **{**ADVANCED, **overrides})
    response = client.post("/api/admin/models/", json=body, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def submit(client, model_id, **overrides):
    fields = {
        "request_id": str(uuid.uuid4()),
        "model": model_id,
        "prompt": "高级参数",
        "size": "1024x1024",
        "count": 1,
        **overrides,
    }
    return client.post("/api/jobs/", data=fields, headers=csrf(client))


def test_advanced_options_reach_adapter_and_record_usage_and_actual(client, monkeypatch):
    model_id = configured_model(client)
    response = submit(
        client,
        model_id,
        output_format="webp",
        output_compression="80",
        complexity="low",
        moderation="low",
        input_fidelity="high",
        background="transparent",
    )
    assert response.status_code == 202, response.text
    calls = []

    def generate(*_args, **options):
        calls.append(options)
        assert options["output_format"] == "webp"
        assert options["output_compression"] == 80
        assert options["complexity"] == "low"
        assert options["moderation"] == "low"
        assert options["input_fidelity"] == "high"
        assert options["background"] == "transparent"
        assert options["safety_identifier"].startswith("user_")
        return GenerationResult(
            [GeneratedImage(png(), "image/png", "png")],
            usage={"input_tokens": 12, "output_tokens": 34},
            actual={"output_format": "webp", "quality": "high", "size": "1024x1024"},
        )

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    assert process_next_job(client.app.state.session_factory, client.app.state.settings)
    assert len(calls) == 1
    with client.app.state.session_factory() as db:
        job = db.get(Job, uuid.UUID(response.json()["id"]))
        assert job.status == "succeeded"
        assert (
            job.output_format,
            job.output_compression,
            job.complexity,
            job.moderation,
            job.input_fidelity,
        ) == ("webp", 80, "low", "low", "high")
        assert job.usage == {"input_tokens": 12, "output_tokens": 34}
        assert job.actual["output_format"] == "webp"
    detail = client.get(f"/api/jobs/{response.json()['id']}/").json()
    assert detail["usage"]["input_tokens"] == 12
    assert detail["actual"]["quality"] == "high"


@pytest.mark.parametrize(
    "capabilities,submitted,message",
    [
        ({"output_formats": ["png"]}, {"output_format": "webp"}, "输出格式"),
        ({"supports_output_compression": False}, {"output_compression": "50"}, "压缩率"),
        ({"complexity_options": []}, {"complexity": "high"}, "规划复杂度"),
        ({"moderation_options": []}, {"moderation": "low"}, "内容审核"),
        ({"supports_input_fidelity": False}, {"input_fidelity": "high"}, "输入保真度"),
    ],
)
def test_undeclared_capabilities_are_rejected_before_queueing(
    client, capabilities, submitted, message
):
    model_id = configured_model(client, **capabilities)
    response = submit(client, model_id, **submitted)
    assert response.status_code == 400
    assert message in response.json()["error"]


def test_protocol_combinations_reject_incompatible_formats(client):
    model_id = configured_model(client)
    transparent = submit(client, model_id, output_format="jpeg", background="transparent")
    assert transparent.status_code == 400 and "透明背景" in transparent.json()["error"]
    compressed = submit(client, model_id, output_format="png", output_compression="50")
    assert compressed.status_code == 400 and "压缩率" in compressed.json()["error"]


def test_mask_and_markup_are_persisted_and_mutually_exclusive(client, monkeypatch):
    model_id = configured_model(client)
    reference = png()
    mask = png(alpha=True)
    fields = {
        "request_id": str(uuid.uuid4()),
        "model": model_id,
        "prompt": "遮罩编辑",
        "size": "1024x1024",
        "count": 1,
    }
    created = client.post(
        "/api/jobs/",
        data=fields,
        headers=csrf(client),
        files=[
            ("references", ("reference.png", reference, "image/png")),
            ("mask", ("mask.png", mask, "image/png")),
        ],
    )
    assert created.status_code == 202, created.text
    calls = []

    def generate(*_args, **options):
        calls.append(options)
        assert options["mask"].data == mask and options["markup"] is None
        return [GeneratedImage(reference, "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    assert process_next_job(client.app.state.session_factory, client.app.state.settings)
    assert len(calls) == 1
    with client.app.state.session_factory() as db:
        job = db.get(Job, uuid.UUID(created.json()["id"]))
        assert job.mask_extension == "png" and job.markup_extension == ""
    detail = client.get(f"/api/jobs/{created.json()['id']}/").json()
    assert detail["has_mask"] is True and detail["has_markup"] is False

    conflicting = client.post(
        "/api/jobs/",
        data={**fields, "request_id": str(uuid.uuid4())},
        headers=csrf(client),
        files=[
            ("references", ("reference.png", reference, "image/png")),
            ("mask", ("mask.png", mask, "image/png")),
            ("markup", ("markup.png", png(alpha=True), "image/png")),
        ],
    )
    assert conflicting.status_code == 400 and "不能同时使用" in conflicting.json()["error"]
    missing = client.post(
        "/api/jobs/",
        data={**fields, "request_id": str(uuid.uuid4())},
        headers=csrf(client),
        files=[("mask", ("mask.png", mask, "image/png"))],
    )
    assert missing.status_code == 400 and "参考图" in missing.json()["error"]


def test_mask_must_match_first_reference_dimensions(client):
    model_id = configured_model(client)
    response = client.post(
        "/api/jobs/",
        data={
            "request_id": str(uuid.uuid4()),
            "model": model_id,
            "prompt": "尺寸不一致",
            "size": "1024x1024",
            "count": 1,
        },
        headers=csrf(client),
        files=[
            ("references", ("reference.png", png(), "image/png")),
            ("mask", ("mask.png", png((16, 16), alpha=True), "image/png")),
        ],
    )
    assert response.status_code == 400 and "尺寸" in response.json()["error"]


def test_model_catalog_variants_expose_capability_field_names(client):
    model_id = configured_model(client)
    model = client.get("/api/models/").json()[0]
    assert model["id"] == model_id
    for field in (
        "output_formats",
        "supports_output_compression",
        "complexity_options",
        "moderation_options",
        "supports_input_fidelity",
        "supports_mask",
        "supports_markup",
        "supports_custom_size",
    ):
        assert field in model["variants"][0]
    assert model["variants"][0]["supports_mask"] is True
    assert model["variants"][0]["supports_custom_size"] is False
    assert not {"output_compression", "input_fidelity", "mask", "markup", "custom_size"} & set(
        model["variants"][0]
    )


def test_input_fidelity_follows_known_model_generations(client):
    mini = configured_model(client, name="gpt-image-1-mini")
    rejected = submit(client, mini, input_fidelity="high")
    assert rejected.status_code == 400
    assert "仅支持低" in rejected.json()["error"]
    assert submit(client, mini, input_fidelity="low").status_code == 202


def test_gpt_image_2_omits_input_fidelity(client):
    newer = configured_model(client, name="gpt-image-2")
    rejected = submit(client, newer, input_fidelity="high")
    assert rejected.status_code == 400
    assert "不支持输入保真度" in rejected.json()["error"]


def test_gpt_image_1_generation_cannot_enable_arbitrary_size(client):
    login_admin(client)
    channel = create_channel(client)
    body = model_payload(
        channel["id"],
        name="gpt-image-1.5",
        sizes=["1024x1024"],
        supports_custom_size=True,
    )
    response = client.post("/api/admin/models/", json=body, headers=csrf(client))
    assert response.status_code == 422
    assert "标准尺寸" in response.json()["error"]


def test_unknown_gateway_model_uses_admin_size_whitelist(client):
    model_id = configured_model(
        client,
        sizes=["1024x1024", "1280x720"],
        supports_custom_size=False,
    )
    allowed = submit(client, model_id, size="1280x720")
    assert allowed.status_code == 202, allowed.text
    rejected = submit(client, model_id, size="1344x768")
    assert rejected.status_code == 400 and "尺寸" in rejected.json()["error"]
