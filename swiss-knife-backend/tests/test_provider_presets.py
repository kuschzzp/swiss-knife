"""Wire-contract regressions: mocked transport, no paid provider calls."""

import base64
import json
from io import BytesIO

import httpx
import pytest
from PIL import Image
from support import (
    ADMIN_API,
    CHANNEL_DATA,
    create_channel,
    csrf,
    login_admin,
    model_payload,
    register_member,
)

from app.providers import ProviderError, ReferenceImage, generate_images
from app.providers.catalog import discover_catalog
from app.providers.presets import GPT_IMAGE_SIZES, suggested_model_sizes


@pytest.mark.parametrize(
    "model",
    [
        "gpt-image-2",
        "gpt-image-2-2026-04-21",
        "gpt-image-2.5",
        "gpt-image-2.5-sunburst",
        "gpt-image-2.5-flare-2026-09-08",
        "gpt-image-2.6-flare",
    ],
)
def test_known_gpt_image_profiles_offer_common_ratios(model):
    assert suggested_model_sizes("openai", model) == list(GPT_IMAGE_SIZES)
    assert "864x1536" in suggested_model_sizes("openai", model)


def test_discovery_profiles_only_change_new_known_models(client, monkeypatch):
    login_admin(client)
    channel = create_channel(client)
    existing = client.post(
        "/api/admin/models/",
        headers=csrf(client),
        json=model_payload(channel["id"], name="gpt-image-2", sizes=["1024x1024"]),
    )
    assert existing.status_code == 201
    monkeypatch.setattr(
        "app.admin.services.channels.discover_catalog",
        lambda *args: {
            "models": [
                {"upstream_model": model, "image_candidate": True}
                for model in (
                    "gpt-image-2",
                    "gpt-image-2.5-sunburst",
                    "unknown-image",
                )
            ],
            "source": "remote",
            "notice": "离线目录",
        },
    )
    from app.admin.services.channels import discover_channel

    with client.app.state.session_factory() as db:
        rows = discover_channel(channel["id"], client.app.state.settings, db)["models"]
    by_model = {row["upstream_model"]: row for row in rows}
    assert by_model["gpt-image-2"]["sizes"] == ["1024x1024"]
    assert not by_model["gpt-image-2"]["supports_reference"]
    new = by_model["gpt-image-2.5-sunburst"]
    assert new["sizes"] == list(GPT_IMAGE_SIZES) and new["supports_reference"]
    assert not new["enabled"] and not new["configured"]
    assert by_model["unknown-image"]["sizes"] == ["1024x1024"]
    assert not by_model["unknown-image"]["supports_reference"]


@pytest.fixture
def png():
    output = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(output, "PNG")
    return output.getvalue()


@pytest.mark.parametrize(
    "protocol,count,size",
    [
        ("qwen_image", 3, "1024x1024"),
        ("seedream", 2, "2048x2048"),
        ("siliconflow", 1, "1024x1024"),
        ("gemini", 1, "1536x1024"),
    ],
)
def test_native_reference_wire_contracts(monkeypatch, png, protocol, count, size):
    original_client = httpx.Client
    calls = []
    encoded = base64.b64encode(png).decode()

    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        if protocol == "gemini":
            assert request.url.path.endswith("/models/test-image:generateContent")
            assert request.headers["x-goog-api-key"] == "test-key"
            assert "authorization" not in request.headers
            assert body["contents"][0]["parts"][1]["inlineData"]["data"] == encoded
            assert body["generationConfig"]["imageConfig"] == {
                "aspectRatio": "3:2",
                "imageSize": "2K",
            }
            response = {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "thought": True,
                                    "inlineData": {"mimeType": "image/png", "data": encoded},
                                },
                                {"inlineData": {"mimeType": "image/png", "data": encoded}},
                            ]
                        }
                    }
                ]
            }
        else:
            assert request.url.path == "/v1/images/generations"
            assert request.headers["authorization"] == "Bearer test-key"
            assert body["image"] == f"data:image/png;base64,{encoded}"
            assert body["image_size" if protocol == "siliconflow" else "size"] == size
            assert "quality" not in body and "background" not in body
            if protocol == "qwen_image":
                assert body["n"] == count
            elif protocol == "seedream":
                assert "n" not in body
                assert body["sequential_image_generation"] == "auto"
                assert body["sequential_image_generation_options"] == {"max_images": count}
            else:
                assert "n" not in body and "batch_size" not in body and "size" not in body
                assert "x-enable-watermark" not in request.headers
            response = {"images" if protocol == "siliconflow" else "data": [{"b64_json": encoded}]}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(response).encode()))

    monkeypatch.setattr(
        "app.providers.transport.httpx.Client",
        lambda **kw: original_client(transport=httpx.MockTransport(handler), **kw),
    )
    images = generate_images(
        protocol,
        base_url="https://provider.test/v1",
        api_key="test-key",
        model="test-image",
        prompt="蓝色杯子",
        size=size,
        count=count,
        reference=ReferenceImage(png, "cup.png", "image/png"),
    )
    assert len(calls) == 1 and len(images) == 1 and images[0].data == png


@pytest.mark.parametrize(
    "protocol,options",
    [
        ("siliconflow", {"count": 2}),
        ("gemini", {"count": 2}),
        ("qwen_image", {"count": 7}),
        ("seedream", {"quality": "high"}),
        ("qwen_image", {"background": "transparent"}),
        ("gemini", {"size": "1000x999"}),
    ],
)
def test_impossible_parameters_fail_before_a_billable_request(monkeypatch, protocol, options):
    def forbidden(**_):
        pytest.fail("Unsupported options must not reach HTTP")

    monkeypatch.setattr("app.providers.transport.httpx.Client", forbidden)
    with pytest.raises(ProviderError) as error:
        generate_images(
            protocol,
            **{
                "base_url": "https://provider.test/v1",
                "api_key": "test-key",
                "model": "test-image",
                "prompt": "cup",
                "size": "auto",
                **options,
            },
        )
    assert not error.value.uncertain


def test_builtin_discovery_is_explicit_and_makes_no_authentication_claim(monkeypatch):
    monkeypatch.setattr(
        "app.providers.catalog.httpx.Client", lambda **_: pytest.fail("Builtin is not remote")
    )
    for protocol in ("qwen_image", "seedream"):
        catalog = discover_catalog("https://provider.test/v1", "unverified", protocol)
        assert catalog["source"] == "builtin" and "没有向上游验证" in catalog["notice"]
        assert catalog["models"]


def test_gemini_discovery_paginates_with_header_key(monkeypatch):
    original_client = httpx.Client
    calls = []

    def handler(request):
        calls.append(request)
        assert (
            "authorization" not in request.headers
            and request.headers["x-goog-api-key"] == "test-key"
        )
        assert "key=" not in str(request.url)
        if len(calls) == 1:
            payload = {"models": [{"name": "models/image-a"}], "nextPageToken": "second"}
        else:
            assert request.url.params["pageToken"] == "second"
            payload = {"models": [{"name": "models/text-model"}]}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(payload).encode()))

    monkeypatch.setattr(
        "app.providers.catalog.httpx.Client",
        lambda **kw: original_client(transport=httpx.MockTransport(handler), **kw),
    )
    catalog = discover_catalog("https://provider.test/v1beta", "test-key", "gemini")
    assert catalog["source"] == "remote" and len(catalog["models"]) == 2 and len(calls) == 2


def test_presets_require_admin_and_do_not_configure_models(client):
    path = f"{ADMIN_API}/channel-presets/"
    assert client.get(path).status_code == 401
    login_admin(client)
    presets = client.get(path).json()
    assert {row["protocol"] for row in presets} == {
        "openai",
        "gemini",
        "qwen_image",
        "seedream",
        "siliconflow",
    }
    assert len({row["id"] for row in presets}) == len(presets) == 6
    assert all("api_key" not in row for row in presets)
    assert client.get(f"{ADMIN_API}/models/").json() == []
    register_member(client, **{"username": "regular", "password": "regular-test-password"})
    assert client.get(path).status_code == 403


def test_key_origin_change_and_protocol_capability_validation_are_atomic(client):
    login_admin(client)
    channel = create_channel(client)
    path = f"{ADMIN_API}/channels/{channel['id']}/"
    for change in ({"base_url": "https://another.test/v1"}, {"protocol": "gemini"}):
        result = client.put(
            path, json={**CHANNEL_DATA, **change, "api_key": ""}, headers=csrf(client)
        )
        assert result.status_code == 422
        assert client.get(f"{ADMIN_API}/channels/").json()[0]["protocol"] == "openai"
    # Same origin path edits retain the stored encrypted key.
    assert (
        client.put(
            path,
            json={**CHANNEL_DATA, "base_url": "https://images.example.test/v2", "api_key": ""},
            headers=csrf(client),
        ).status_code
        == 200
    )
    result = client.put(
        path,
        json={**CHANNEL_DATA, "protocol": "siliconflow", "api_key": "replacement-key"},
        headers=csrf(client),
    )
    assert result.status_code == 200 and result.json()["capabilities"]["max_images"] == 1
    endpoint = f"{ADMIN_API}/channels/{channel['id']}/models/"
    model = model_payload(channel["id"], max_images=2)
    assert client.post(f"{ADMIN_API}/models/", json=model, headers=csrf(client)).status_code == 422
    model.pop("channel_id")
    assert client.put(endpoint, json={"models": [model]}, headers=csrf(client)).status_code == 422
    assert client.get(f"{ADMIN_API}/models/").json() == []
