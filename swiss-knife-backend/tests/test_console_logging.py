"""控制台日志契约：关联编号、异常传播、并发隔离、脱敏与配置可重复初始化。"""

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.logging import ConsoleFormatter, log_context, log_event, logging_config
from app.core.request_logging import RequestLoggingMiddleware
from app.core.settings import Settings
from main import create_app

LOGGER = logging.getLogger("app.test_console")
PRIVATE = "private-input-must-never-reach-console"


@pytest.mark.parametrize("mode", ["text", "json"])
def test_formatter_redacts_fields_values_urls_and_exception_text(caplog, mode):
    """不依赖密钥固定前缀；任意异常消息、源代码行和用户字段都不能漏出。"""
    caplog.set_level(logging.INFO)
    with log_context(request_id="request-one", job_id="job-one"):
        try:
            raise OSError(28, PRIVATE)
        except OSError:
            log_event(
                LOGGER,
                logging.ERROR,
                "test.failed",
                "保存失败",
                exc_info=True,
                prompt=PRIVATE,
                api_key=PRIVATE,
                body={"value": PRIVATE},
                upstream_url="https://user:password@example.com/secret-path?key=" + PRIVATE,
                reason="write_failed",
                metadata={"cookie": PRIVATE, "count": 1},
            )
    record = next(record for record in caplog.records if record.name == LOGGER.name)
    output = ConsoleFormatter(service="worker", log_format=mode).format(record)
    assert PRIVATE not in output
    assert "user:password" not in output and "secret-path" not in output
    assert "OSError" in output and "28" in output
    assert "test_console_logging.py:" in output
    assert "request-one" in output and "job-one" in output and "write_failed" in output
    if mode == "json":
        data = json.loads(output)
        assert data["service"] == "worker" and data["metadata"] == {"count": 1}
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}", data["timestamp"])
        assert "event" not in data


def test_formatter_handles_prefabricated_tracebacks_and_bad_format_arguments():
    """Uvicorn会把栈当普通消息；格式化失败也不能让logging回显原始args。"""
    formatter = ConsoleFormatter(log_format="json", sensitive_values=(PRIVATE,))
    traceback_record = logging.LogRecord(
        "uvicorn.error",
        logging.ERROR,
        __file__,
        1,
        "Traceback (most recent call last):\n  source\nRuntimeError: " + PRIVATE,
        (),
        None,
    )
    assert PRIVATE not in formatter.format(traceback_record)
    malformed = logging.LogRecord("app.test", logging.ERROR, __file__, 1, "%d", (PRIVATE,), None)
    assert PRIVATE not in formatter.format(malformed)
    plain = logging.LogRecord(
        "app.test",
        logging.WARNING,
        __file__,
        1,
        "Bearer sk-demo-key password=" + PRIVATE,
        (),
        None,
    )
    rendered = formatter.format(plain)
    assert PRIVATE not in rendered and "sk-demo-key" not in rendered


def test_exception_causes_keep_locations_without_raw_messages(caplog):
    caplog.set_level(logging.ERROR)
    try:
        try:
            raise ValueError(PRIVATE)
        except ValueError as cause:
            raise RuntimeError(PRIVATE) from cause
    except RuntimeError:
        log_event(LOGGER, logging.ERROR, "test.chained", "调用失败", exc_info=True)
    output = ConsoleFormatter(log_format="json").format(caplog.records[-1])
    assert PRIVATE not in output
    assert "ValueError" in output and "RuntimeError" in output
    assert json.loads(output)["error_causes"][0].startswith("ValueError | ")


def test_nested_context_is_frozen_and_restored(caplog):
    caplog.set_level(logging.INFO)
    with log_context(request_id="one"):
        with log_context(job_id="job-one"):
            log_event(LOGGER, logging.INFO, "inner", "内部")
        log_event(LOGGER, logging.INFO, "outer", "外部")
    log_event(LOGGER, logging.INFO, "done", "结束")
    records = [record for record in caplog.records if record.name == LOGGER.name]
    assert records[-3].log_context == {"request_id": "one", "job_id": "job-one"}
    assert records[-2].log_context == {"request_id": "one"}
    assert records[-1].log_context == {}


def test_http_ids_concurrent_context_and_sensitive_query_are_isolated(caplog):
    caplog.set_level(logging.INFO, logger="app.http")
    caplog.set_level(logging.INFO, logger=LOGGER.name)
    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)

    @app.get("/api/objects/{object_id}/")
    async def endpoint(request: Request, object_id: str):
        await asyncio.sleep(0.01)
        log_event(LOGGER, logging.INFO, "test.endpoint", "处理接口")
        return {"request_id": request.state.request_id}

    async def requests():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://test"
        ) as client:
            return await asyncio.gather(
                *[
                    client.get(
                        "/api/objects/" + PRIVATE + "/?prompt=" + PRIVATE,
                        headers={"X-Request-ID": PRIVATE},
                    )
                    for _ in range(2)
                ]
            )

    responses = asyncio.run(requests())
    ids = {response.headers["X-Request-ID"] for response in responses}
    assert len(ids) == 2 and all(re.fullmatch(r"[0-9a-f]{32}", value) for value in ids)
    for response in responses:
        assert response.json()["request_id"] == response.headers["X-Request-ID"]
    records = [record for record in caplog.records if record.name in {"app.http", LOGGER.name}]
    assert {record.log_context["request_id"] for record in records} == ids
    assert PRIVATE not in "\n".join(
        ConsoleFormatter(log_format="json").format(record) for record in records
    )
    assert all(
        record.fields["path"] == "/api/objects/{object_id}/"
        for record in records
        if record.name == "app.http"
    )


def test_http_failure_keeps_original_exception_and_browser_request_id(client, caplog):
    caplog.set_level(logging.ERROR, logger="app.http")

    @client.app.get("/api/logging-error/")
    def broken():
        raise RuntimeError(PRIVATE)

    # 原有补偿/回滚测试依赖异常传播，日志不能吞掉业务异常来改变这些契约。
    with pytest.raises(RuntimeError, match=PRIVATE):
        client.get("/api/logging-error/")
    browser = TestClient(client.app, raise_server_exceptions=False)
    response = browser.get("/api/logging-error/")
    assert response.status_code == 500
    assert PRIVATE not in response.text
    record = [item for item in caplog.records if getattr(item, "event", "") == "request.failed"][-1]
    assert record.log_context["request_id"] == response.headers["X-Request-ID"]
    assert PRIVATE not in ConsoleFormatter(log_format="json").format(record)
    assert response.headers["Cache-Control"] == "private, no-store"


def test_health_success_is_quiet_and_client_errors_still_have_ids(client, caplog):
    caplog.set_level(logging.INFO, logger="app.http")
    assert client.get("/healthz/").status_code == 200
    assert not [record for record in caplog.records if record.name == "app.http"]
    missing = client.get("/not-a-route?secret=" + PRIVATE)
    bad_host = client.get("/healthz/", headers={"Host": "forbidden.example"})
    assert missing.status_code == 404 and bad_host.status_code == 400
    assert missing.headers["X-Request-ID"] != bad_host.headers["X-Request-ID"]
    records = [record for record in caplog.records if record.name == "app.http"]
    assert len(records) == 2 and all(record.levelno == logging.WARNING for record in records)
    assert PRIVATE not in "\n".join(ConsoleFormatter().format(record) for record in records)


def test_logging_configuration_is_repeatable_and_library_debug_stays_off():
    config = logging_config("DEBUG", "json", "worker")
    assert config["loggers"]["httpcore"]["level"] == "WARNING"
    command = """
import logging
from app.core.logging import configure_logging, log_event
configure_logging(log_format='json')
configure_logging(log_format='json')
log_event(logging.getLogger('app.test'), logging.INFO, 'one.event', '只应输出一次')
"""
    result = subprocess.run(
        [sys.executable, "-c", command],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    lines = result.stdout.splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["message"] == "只应输出一次"
    assert "event" not in json.loads(lines[0])


def test_text_format_has_fixed_millisecond_date_and_bare_request_id(caplog):
    caplog.set_level(logging.INFO)
    with log_context(request_id="1a2b3c4d", job_id="job-one"):
        log_event(LOGGER, logging.INFO, "request.completed", "请求完成", status=200)
    record = caplog.records[-1]
    text = ConsoleFormatter(service="web").format(record)
    assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} INFO", text)
    assert "[web] 1a2b3c4d 请求完成" in text
    assert "event" not in text and "request_id" not in text
    assert "status=200" in text and "job_id=job-one" in text


def test_log_settings_normalize_and_reload_factory_hides_invalid_values(monkeypatch, caplog):
    settings = Settings(_env_file=None, log_level=" debug ", log_format="JSON")
    assert settings.log_level == "DEBUG" and settings.log_format == "json"
    monkeypatch.setenv("STUDIO_LOG_LEVEL", PRIVATE)
    with pytest.raises(RuntimeError) as raised:
        create_app()
    assert PRIVATE not in str(raised.value)
    record = [
        record for record in caplog.records if getattr(record, "event", "") == "config.invalid"
    ][-1]
    assert PRIVATE not in ConsoleFormatter().format(record)


def test_request_cancellation_is_logged_without_swallowing_cancellation(caplog):
    """客户端断开/进程停止仍按ASGI取消，不误报成已发送的500响应。"""
    caplog.set_level(logging.WARNING, logger="app.http")

    async def cancelled(scope, receive, send):
        raise asyncio.CancelledError()

    async def check():
        scope = {"type": "http", "method": "GET", "path": "/api/cancel/", "state": {}}
        middleware = RequestLoggingMiddleware(cancelled)
        with pytest.raises(asyncio.CancelledError):
            await middleware(scope, None, None)

    asyncio.run(check())
    record = next(
        record for record in caplog.records if getattr(record, "event", "") == "request.cancelled"
    )
    assert record.fields["status"] == 499 and not record.fields["response_started"]
