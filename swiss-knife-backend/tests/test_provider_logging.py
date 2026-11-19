"""DEBUG日志可定位上游入参与响应，同时证明密钥、认证信息和图片内容始终不落日志。"""

import json
import logging
from io import BytesIO
from unittest.mock import patch

from app.core.logging import ConsoleFormatter, LibraryLogFilter, log_context, logging_config
from app.core.provider_logging import (
    LOGGER,
    log_provider_request,
    log_provider_response,
    sanitize_provider_payload,
)


def rendered(records, mode="json", **kwargs):
    formatter = ConsoleFormatter(log_format=mode, **kwargs)
    return [formatter.format(record) for record in records if record.name == LOGGER.name]


def test_info_level_does_not_build_or_log_provider_payload(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER.name)
    with patch("app.core.provider_logging.sanitize_provider_payload") as sanitize:
        log_provider_request("openai", "images.generate", {"prompt": "不应输出"})
        log_provider_response("openai", "images.generate", {"data": []}, status=200)
    sanitize.assert_not_called()
    assert not rendered(caplog.records)


def test_debug_request_shows_parameters_but_redacts_credentials_and_binary_images(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER.name)
    key = "arbitrary-private-provider-value"
    with log_context(request_id="req-debug", job_id="job-debug"):
        log_provider_request(
            "openai",
            "images.edit",
            {
                "model": "image-model",
                "prompt": "画一只戴帽子的猫",
                "n": 2,
                "quality": "high",
                "api_key": key,
                "headers": {"Authorization": "Bearer other-key", "Cookie": "sid=hidden-cookie"},
                "image": [("portrait.png", b"private-image-bytes", "image/png")],
                "note": "upstream echoed " + key,
            },
            api_key=key,
        )
    data = json.loads(rendered(caplog.records)[0])
    assert data["request_id"] == "req-debug" and data["job_id"] == "job-debug"
    parameters = data["parameters"]
    assert parameters["prompt"] == "画一只戴帽子的猫"
    assert parameters["model"] == "image-model" and parameters["n"] == 2
    assert parameters["quality"] == "high"
    assert "event" not in data
    for output in rendered(caplog.records) + rendered(caplog.records, "text"):
        assert key not in output and "other-key" not in output and "hidden-cookie" not in output
        assert "private-image-bytes" not in output
        assert '"bytes": 19' in output


def test_debug_response_keeps_error_and_usage_while_summarizing_both_image_protocols(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER.name)
    log_provider_response(
        "openai",
        "images.generate",
        {
            "error": {"code": "invalid_size", "message": "size参数不支持"},
            "data": [{"b64_json": "short-base64-image"}],
            "usage": {"total_tokens": 123},
        },
        status=400,
    )
    log_provider_response(
        "gemini",
        "models.generate_content",
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inline_data": {
                                    "mime_type": "image/png",
                                    "data": b"private-google-image",
                                }
                            },
                            {"text": "生成说明"},
                        ]
                    },
                    "finish_reason": "STOP",
                }
            ],
        },
        status=200,
    )
    values = [json.loads(line) for line in rendered(caplog.records)]
    assert values[0]["upstream_status"] == 400
    assert values[0]["result"]["error"]["message"] == "size参数不支持"
    assert values[0]["result"]["usage"]["total_tokens"] == 123
    assert "生成说明" in json.dumps(values[1], ensure_ascii=False)
    text = "\n".join(rendered(caplog.records))
    assert "short-base64-image" not in text and "private-google-image" not in text
    assert "image/png" in text and "encoded_media" in text


def test_trace_limits_unknown_objects_and_application_secrets_are_protected(caplog):
    class NeverRead(BytesIO):
        def read(self, *_args):
            raise AssertionError("调试日志不应读取上传文件")

    secret = "application-secret-key-123456789"
    payload = sanitize_provider_payload(
        {
            "prompt": "提示词" * 20_000,
            "file": NeverRead(b"private"),
            "headers": {"x-goog-api-key": "private-google-key"},
            "image": "small-encoded-image",
            "url": "https://user:pass@example.com/img?secret=private-url-token",
            "float": float("nan"),
        }
    )
    assert "已截断" in payload["prompt"]
    assert payload["file"] == {"kind": "NeverRead"}
    assert payload["float"] is None
    assert "private-url-token" not in json.dumps(payload)
    assert "small-encoded-image" not in json.dumps(payload)
    caplog.set_level(logging.DEBUG, logger=LOGGER.name)
    log_provider_request("openai", "images.generate", {"prompt": secret})
    assert secret not in rendered(caplog.records, sensitive_values=(secret,))[0]


def test_sdk_loggers_cannot_bypass_quiet_filter_even_if_they_enable_debug():
    quiet = LibraryLogFilter()
    config = logging_config("DEBUG")
    for name in (
        "httpx2",
        "httpcore2",
        "openai._base_client",
        "google_genai._api_client",
        "google.genai.models",
    ):
        debug = logging.LogRecord(name, logging.DEBUG, __file__, 1, "SDK原始请求", (), None)
        assert not quiet.filter(debug)
    assert config["loggers"]["openai"]["level"] == "WARNING"
    assert "library_quiet" in config["handlers"]["console"]["filters"]
    app_debug = logging.LogRecord(LOGGER.name, logging.DEBUG, __file__, 1, "已脱敏请求", (), None)
    assert quiet.filter(app_debug)
