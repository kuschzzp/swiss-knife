"""上游错误实际传输、脱敏和任务持久化回归；不请求任何真实服务。"""

import json
import logging

import httpx2 as httpx
import pytest
from support import login_admin
from test_generation_lifecycle import queued_member_job

from app.generation.execution import process_next_job
from app.providers import ProviderError, ProviderUncertain, generate_images
from app.providers.errors import describe_upstream_error, sanitize_error_text

API_KEY = "nonstandard-provider-key-12345"


@pytest.fixture
def upstream(monkeypatch):
    """替换真实HTTP传输，保留流式读取与认证请求构建流程。"""
    calls = []

    def configure(status=400, payload=None, content=None):
        body = (
            json.dumps(payload, ensure_ascii=False).encode()
            if payload is not None
            else content or b""
        )

        def handler(request):
            calls.append(request)
            return httpx.Response(status, stream=httpx.ByteStream(body))

        monkeypatch.setattr(
            "app.providers.sdk._make_transport",
            lambda: httpx.MockTransport(handler),
        )
        return calls

    return configure


def generate(protocol="openai"):
    return generate_images(
        protocol,
        base_url="https://provider.example/v1",
        api_key=API_KEY,
        model="test-image",
        prompt="错误显示测试",
        size="auto",
    )


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500, 502])
def test_http_error_preserves_status_code_and_explanation_without_retries(upstream, caplog, status):
    caplog.set_level(logging.INFO)
    calls = upstream(
        status,
        {"error": {"code": "invalid_size", "message": "尺寸不受支持，请使用auto", "param": "size"}},
    )
    exception = ProviderUncertain if status >= 500 else ProviderError
    with pytest.raises(exception) as caught:
        generate()
    assert f"HTTP {status}" in caught.value.message
    assert "invalid_size" in caught.value.message
    assert "尺寸不受支持" in caught.value.message
    assert "size" in caught.value.message
    assert len(calls) == 1
    assert "尺寸不受支持" not in caplog.text
    assert API_KEY not in caplog.text


def test_http_200_error_preserves_nested_message_and_masks_actual_key(upstream):
    upstream(
        200,
        {"error": {"code": "invalid_api_key", "message": f"模型访问失败，使用的Key为 {API_KEY}"}},
    )
    with pytest.raises(ProviderUncertain) as caught:
        generate()
    assert "HTTP 200" in caught.value.message
    assert "invalid_api_key" in caught.value.message
    assert "模型访问失败" in caught.value.message
    assert API_KEY not in caught.value.message


@pytest.mark.parametrize("protocol", ["openai", "gemini"])
def test_google_style_structured_error_is_preserved(upstream, protocol):
    upstream(
        403,
        {"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "Model access denied"}},
    )
    with pytest.raises(ProviderError) as caught:
        generate(protocol)
    assert "PERMISSION_DENIED" in caught.value.message
    assert "Model access denied" in caught.value.message


@pytest.mark.parametrize(
    "content",
    [
        b"upstream model temporarily unavailable",
        b"<html><head><style>secret-style</style></head><body><h1>502 Bad Gateway</h1><p>upstream model temporarily unavailable</p><script>secret-script</script></body></html>",
    ],
)
def test_proxy_plain_text_and_html_keep_readable_reason(upstream, content):
    upstream(502, content=content)
    with pytest.raises(ProviderUncertain) as caught:
        generate()
    assert "HTTP 502" in caught.value.message
    assert "upstream model temporarily unavailable" in caught.value.message
    assert "<html>" not in caught.value.message
    assert "secret-script" not in caught.value.message
    assert "secret-style" not in caught.value.message


def test_safe_fields_do_not_leak_unrelated_payload_and_credentials():
    message = describe_upstream_error(
        {
            "error": {
                "code": "invalid_size",
                "message": f"invalid size; key={API_KEY}; Authorization: Bearer extra-auth; api_key=other-key; https://user:pass@provider.example/images?token=url-token",
                "request": {"prompt": "private-request-prompt"},
                "headers": {"Cookie": "session=private-cookie"},
            }
        },
        status=400,
        api_key=API_KEY,
    )
    assert "invalid_size" in message and "invalid size" in message
    for secret in (
        API_KEY,
        "extra-auth",
        "other-key",
        "user:pass",
        "url-token",
        "private-request-prompt",
        "private-cookie",
    ):
        assert secret not in message
    assert "bad_key" in sanitize_error_text(
        "bad_key; sk-abcdefghijk0123456789; password=private-password"
    )
    assert "private-password" not in sanitize_error_text("password=private-password")


def test_long_errors_remain_bounded_after_redaction_and_keep_error_code():
    text = describe_upstream_error(
        {"error": {"code": "unsupported_parameter", "message": API_KEY + " 无效参数" * 300}},
        status=400,
        api_key=API_KEY,
    )
    assert len(text) <= 500
    assert "unsupported_parameter" in text
    assert API_KEY not in text
    assert "已截断" in text


@pytest.mark.parametrize(
    "payload, expected",
    [
        (
            {
                "promptFeedback": {
                    "blockReason": "SAFETY",
                    "blockReasonMessage": "Blocked by image safety policy",
                }
            },
            "Blocked by image safety policy",
        ),
        (
            {
                "candidates": [
                    {
                        "finishReason": "SAFETY",
                        "finishMessage": "Image output blocked",
                        "content": {"parts": []},
                    }
                ]
            },
            "Image output blocked",
        ),
    ],
)
def test_gemini_no_image_reports_blocking_reason(upstream, payload, expected):
    upstream(200, payload)
    with pytest.raises(ProviderUncertain) as caught:
        generate("gemini")
    assert "SAFETY" in caught.value.message
    assert expected in caught.value.message


def test_worker_persists_real_upstream_error_in_user_and_admin_job_responses(client, upstream):
    queued = queued_member_job(client)
    calls = upstream(
        502, {"error": {"code": "provider_unavailable", "message": "The selected model is offline"}}
    )
    assert process_next_job(client.app.state.session_factory, client.app.state.settings)
    record = client.get(f"/api/jobs/{queued['id']}/").json()
    assert record["status"] == "failed" and record["images"] == []
    assert "HTTP 502" in record["error"]
    assert "provider_unavailable" in record["error"]
    assert "The selected model is offline" in record["error"]
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50
    login_admin(client)
    detail = client.get(f"/api/admin/jobs/{queued['id']}/").json()
    assert detail["error"] == record["error"]
    assert len(calls) == 1
