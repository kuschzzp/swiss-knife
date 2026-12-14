import uuid
from io import BytesIO

from PIL import Image
from support import (
    ADMIN_API,
    configure_routes,
    create_channel,
    csrf,
    login_admin,
    model_payload,
    submit,
)

from app.generation.execution import process_next_job
from app.persistence.models import ImageModel, Job
from app.providers import GeneratedImage


def test_options_are_preserved_despite_model_metadata_and_preserve_retry_identity(
    client, monkeypatch
):
    login_admin(client)
    settings = client.app.state.settings
    (channel_id, model_id), (_, two_model), (_, premium_model) = configure_routes(client, settings)
    with client.app.state.session_factory.begin() as db:
        db.get(ImageModel, model_id).quality_options = ["low"]
        db.get(ImageModel, model_id).background_options = ["transparent"]
        db.get(ImageModel, two_model).quality_options = ["low"]
        db.get(ImageModel, two_model).background_options = ["opaque"]
        db.get(ImageModel, premium_model).quality_options = ["high"]
        db.get(ImageModel, premium_model).background_options = ["opaque"]

    catalog = client.get("/api/models/").json()
    model = next(row for row in catalog if row["id"] == model_id)
    assert model["quality_options"] == ["low"]
    assert model["background_options"] == ["transparent"]
    assert len(model["variants"]) == 1
    assert model["channel_id"] == channel_id

    fields = {
        "request_id": str(uuid.uuid4()),
        "model": model_id,
        "prompt": "参数组合",
        "size": "1024x1024",
        "count": 2,
        "quality": "high",
        "background": "transparent",
    }
    response = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert response.status_code == 202, response.text
    created = response.json()
    assert created["quality"] == "high" and created["background"] == "transparent"
    with client.app.state.session_factory() as db:
        assert db.get(Job, uuid.UUID(created["id"])).channel_id == channel_id
    retry = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert retry.status_code == 200 and retry.json()["id"] == created["id"]
    for changed in [{"quality": "auto"}, {"background": "auto"}]:
        assert (
            client.post("/api/jobs/", data={**fields, **changed}, headers=csrf(client)).status_code
            == 409
        )

    output = BytesIO()
    Image.new("RGBA", (8, 8), (0, 80, 255, 128)).save(output, "PNG")
    calls = []

    def generate(protocol, **options):
        calls.append(options)
        return [GeneratedImage(output.getvalue(), "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    assert process_next_job(client.app.state.session_factory, settings)
    assert len(calls) == 1
    assert calls[0]["quality"] == "high" and calls[0]["background"] == "transparent"
    assert calls[0]["base_url"] == "https://ten.example/v1"
    detail = client.get(f"{ADMIN_API}/jobs/{created['id']}/").json()
    assert detail["quality"] == "high" and detail["background"] == "transparent"
    assert detail["actual_count"] == 1


def test_capabilities_are_explicit_configured_and_discovery_does_not_invent_them(
    client, monkeypatch
):
    login_admin(client)
    channel = create_channel(client)
    body = model_payload(
        channel["id"],
        quality_options=["low", "medium", "high"],
        background_options=["opaque", "transparent"],
        sizes=["auto", "1024x1024"],
    )
    result = client.post(f"{ADMIN_API}/models/", json=body, headers=csrf(client))
    assert result.status_code == 201, result.text
    model_id = result.json()["id"]
    created, _ = submit(client, model_id, size="auto")
    assert created["quality"] == created["background"] == "auto"
    allowed = client.post(
        "/api/jobs/",
        data={
            "request_id": str(uuid.uuid4()),
            "model": model_id,
            "prompt": "测试",
            "size": "auto",
            "quality": "max",
        },
        headers=csrf(client),
    )
    assert allowed.status_code == 202
    invalid = client.post(
        "/api/jobs/",
        data={
            "request_id": str(uuid.uuid4()),
            "model": model_id,
            "prompt": "测试",
            "size": "auto",
            "background": "green",
        },
        headers=csrf(client),
    )
    assert invalid.status_code == 422
    monkeypatch.setattr(
        "app.admin.services.channels.discover_catalog",
        lambda *_: {
            "models": [
                {"upstream_model": "image-a", "image_candidate": True},
                {"upstream_model": "image-b", "image_candidate": True},
            ],
            "source": "remote",
            "notice": "test catalog",
        },
    )
    rows = client.post(
        f"{ADMIN_API}/channels/{channel['id']}/discover/", headers=csrf(client)
    ).json()["models"]
    known, unknown = rows
    assert known["quality_options"] == ["low", "medium", "high"]
    assert known["background_options"] == ["opaque", "transparent"]
    assert unknown["quality_options"] == unknown["background_options"] == []
    saved = client.put(
        f"{ADMIN_API}/channels/{channel['id']}/models/",
        json={"models": [{key: value for key, value in body.items() if key != "channel_id"}]},
        headers=csrf(client),
    )
    assert saved.status_code == 200 and saved.json()["models"][0]["id"] == model_id
    for invalid in [
        {"quality_options": ["low", "low"]},
        {"background_options": ["transparent", "auto"]},
    ]:
        assert (
            client.put(
                f"{ADMIN_API}/models/{model_id}/", json={**body, **invalid}, headers=csrf(client)
            ).status_code
            == 422
        )
