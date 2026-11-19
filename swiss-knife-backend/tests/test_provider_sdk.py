"""官方SDK真实序列化与资源边界回归；所有网络由离线Transport接管。"""

import base64
import json
from io import BytesIO

import httpx2 as httpx
import pytest
from PIL import Image

from app.providers import ProviderUncertain, generate_images
from app.providers.catalog import CatalogError, discover_catalog


class OversizedStream(httpx.AsyncByteStream):
    """没有Content-Length的分块正文；第二块超限后禁止继续读取。"""

    def __init__(self):
        self.reads = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in (b" " * 24, b" " * 24, b"must-not-be-read"):
            self.reads += 1
            yield chunk

    async def aclose(self):
        self.closed = True


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_untrusted_chunked_catalog_is_bounded_before_sdk_parsing(monkeypatch, protocol):
    stream = OversizedStream()
    calls = []

    def upstream(request):
        calls.append(request)
        return httpx.Response(200, stream=stream)

    monkeypatch.setattr("app.providers.catalog.MAX_CATALOG_BYTES", 32)
    monkeypatch.setattr("app.providers.sdk._make_transport", lambda: httpx.MockTransport(upstream))
    with pytest.raises(CatalogError):
        discover_catalog("https://offline.test/proxy/v1beta", "test-key", protocol)
    assert len(calls) == 1 and stream.reads == 2 and stream.closed


@pytest.mark.parametrize("repeat_token", [False, True])
def test_gemini_pagination_is_bounded_without_an_extra_request(monkeypatch, repeat_token):
    calls = []

    def upstream(request):
        calls.append(request)
        assert request.url.path == "/proxy/v1beta/models"
        return httpx.Response(
            200,
            json={
                "models": [{"name": f"models/image-{len(calls)}"}],
                "nextPageToken": "same" if repeat_token else str(len(calls)),
            },
        )

    monkeypatch.setattr("app.providers.sdk._make_transport", lambda: httpx.MockTransport(upstream))
    with pytest.raises(CatalogError, match="分页"):
        discover_catalog("https://offline.test/proxy/v1beta", "test-key", "gemini")
    assert len(calls) == (2 if repeat_token else 10)


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_http_200_error_payload_survives_catalog_sdk_conversion(monkeypatch, protocol):
    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: httpx.MockTransport(
            lambda request: httpx.Response(200, json={"error": {"message": "No image permission"}})
        ),
    )
    with pytest.raises(CatalogError, match="No image permission"):
        discover_catalog("https://offline.test/v1beta", "test-key", protocol)


@pytest.mark.parametrize("protocol,version", [("openai", "v1"), ("gemini", "v1beta")])
def test_sdk_preserves_proxy_prefix_timeout_and_closes_transport(monkeypatch, protocol, version):
    output = BytesIO()
    Image.new("RGB", (8, 8), "red").save(output, "PNG")
    encoded = base64.b64encode(output.getvalue()).decode()
    calls = []

    def upstream(request):
        calls.append(request)
        suffix = "/images/generations" if protocol == "openai" else "/models/image:generateContent"
        assert request.url.path == f"/proxy/{version}{suffix}"
        assert request.extensions["timeout"]["read"] == 120
        assert request.headers["accept-encoding"] == "identity"
        assert json.loads(request.content)
        payload = (
            {"data": [{"b64_json": encoded}]}
            if protocol == "openai"
            else {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"inlineData": {"mimeType": "image/png", "data": encoded}}]
                        }
                    }
                ]
            }
        )
        return httpx.Response(200, json=payload)

    class RecordingTransport(httpx.MockTransport):
        closed = False

        async def aclose(self):
            self.closed = True
            await super().aclose()

    transport = RecordingTransport(upstream)
    monkeypatch.setattr("app.providers.sdk._make_transport", lambda: transport)
    images = generate_images(
        protocol,
        base_url=f"https://offline.test/proxy/{version}/",
        api_key="test-key",
        model="image",
        prompt="红色",
        size="auto",
    )
    assert len(calls) == 1 and images[0].data == output.getvalue() and transport.closed


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_oversized_error_body_still_exposes_known_http_status(monkeypatch, protocol):
    stream = OversizedStream()
    monkeypatch.setattr("app.providers.sdk.MAX_ERROR_BYTES", 32)
    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: httpx.MockTransport(lambda request: httpx.Response(503, stream=stream)),
    )
    with pytest.raises(ProviderUncertain, match="503"):
        generate_images(
            protocol,
            base_url="https://offline.test/v1",
            api_key="test-key",
            model="image",
            prompt="红色",
            size="auto",
        )
    assert stream.reads == 2 and stream.closed
