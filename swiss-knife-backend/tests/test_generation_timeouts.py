"""总时限、失联 Worker 回收与迟到结果回归；全部使用隔离数据库和离线上游。"""

import asyncio
import json
from datetime import timedelta
from threading import Event
from time import monotonic
from uuid import UUID, uuid4

import httpx
import httpx2 as sdk_httpx
import pytest
from sqlalchemy import select
from support import create_channel, csrf, login_admin, model_payload, register_member

from app.core.settings import Settings
from app.generation.execution import mark_finished, process_next_job
from app.generation.maintenance import sweep_timeouts
from app.persistence.database import utc_now
from app.persistence.models import DailyUsage, Job
from app.providers import ProviderUncertain, generate_images


def queued_job(client):
    """真实 HTTP 提交普通用户任务，同时建立个人与全站的额度预留。"""
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/", headers=csrf(client), json=model_payload(channel["id"])
    ).json()
    assert register_member(client, "timeout-member").status_code == 201
    response = client.post(
        "/api/jobs/",
        headers=csrf(client),
        data={
            "request_id": str(uuid4()),
            "model": model["id"],
            "prompt": "测试超时后的记录与额度",
            "size": "1024x1024",
        },
    )
    assert response.status_code == 202
    return UUID(response.json()["id"])


@pytest.mark.parametrize(
    "state,terminal,reserved", [("queued", "failed", 0), ("running", "failed", 0)]
)
def test_timeout_boundary_is_idempotent_and_late_result_cannot_overwrite(
    client, state, terminal, reserved
):
    """到期前不回收；到期后只结算一次，Worker 迟到的成功也不能复活任务。"""
    job_id = queued_job(client)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    settings.generation_timeout_seconds = settings.queue_timeout_seconds = 60
    now = utc_now()
    with factory.begin() as db:
        job = db.get(Job, job_id)
        job.status = state
        job.created_at = now - timedelta(seconds=59)
        job.started_at = now - timedelta(seconds=59) if state == "running" else None
    sweep_timeouts(factory, settings)
    with factory() as db:
        assert db.get(Job, job_id).status == state
    with factory.begin() as db:
        job = db.get(Job, job_id)
        job.created_at = now - timedelta(seconds=61)
        job.started_at = now - timedelta(seconds=61) if state == "running" else None
    sweep_timeouts(factory, settings)
    sweep_timeouts(factory, settings)
    with factory() as db:
        job = db.get(Job, job_id)
        assert job.status == terminal and job.finished_at and job.expires_at
        assert "超时" in job.error
        usages = list(db.scalars(select(DailyUsage)))
        assert len(usages) == 2
        assert all((usage.used, usage.reserved) == (0, reserved) for usage in usages)
    assert not mark_finished(factory, job, Job.Status.SUCCEEDED)
    assert not process_next_job(factory, settings)


def test_web_monitor_expires_queue_without_a_worker(client, monkeypatch):
    """真实 Web 生命周期的独立任务负责回收，测试全程不启动或调用 Worker。"""
    import app.generation.maintenance as maintenance

    job_id = queued_job(client)
    settings, factory = client.app.state.settings, client.app.state.session_factory
    settings.queue_timeout_seconds = 30
    monkeypatch.setattr(maintenance, "JOB_SWEEP_INTERVAL_SECONDS", 0.02)

    # 已经进入 sleep 的第一轮可能使用旧间隔；用同一应用的 portal 单独启动生命周期监控。
    async def observe():
        async with maintenance.monitor_job_timeouts(factory, settings):
            await asyncio.sleep(0.04)
            with factory.begin() as db:
                db.get(Job, job_id).created_at = utc_now() - timedelta(seconds=31)
            async with asyncio.timeout(2):
                while True:
                    with factory() as db:
                        if db.get(Job, job_id).status == "failed":
                            return
                    await asyncio.sleep(0.02)

    client.portal.call(observe)
    assert client.get(f"/api/jobs/{job_id}/").json()["status"] == "failed"
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


def test_legacy_uncertain_is_failed_and_refunded_once_without_extending_retention(client):
    """升级前待确认记录自动归入失败，退款幂等并保持原来的七日到期时间。"""
    job_id = queued_job(client)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    finished = utc_now() - timedelta(days=2)
    expires = finished + timedelta(days=7)
    with factory.begin() as db:
        job = db.get(Job, job_id)
        job.status = Job.Status.UNCERTAIN
        job.finished_at = finished
        job.expires_at = expires
        job.error = "旧版结果待确认"
    sweep_timeouts(factory, settings)
    sweep_timeouts(factory, settings)
    with factory() as db:
        job = db.get(Job, job_id)
        assert job.status == Job.Status.FAILED
        assert job.finished_at == finished and job.expires_at == expires
        assert "待确认" not in job.error
        assert all((row.used, row.reserved) == (0, 0) for row in db.scalars(select(DailyUsage)))
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


class Heartbeats(httpx.AsyncByteStream, sdk_httpx.AsyncByteStream):
    """不断发送小于旧缓冲区的空白，并记录取消后是否关闭响应。"""

    closed = False

    async def __aiter__(self):
        while True:
            yield b" "
            await asyncio.sleep(0.01)

    async def aclose(self):
        self.closed = True


@pytest.mark.parametrize("stage", ["headers", "heartbeats", "download"])
def test_absolute_deadline_interrupts_network_and_closes_connection(monkeypatch, stage):
    """无响应头、持续心跳和后续下载均受同一总预算约束，且不能重发付费 POST。"""
    stream = Heartbeats()
    calls = []
    cancelled = []

    async def handler(request):
        calls.append(request.method)
        if stage == "headers":
            try:
                await asyncio.sleep(60)
            finally:
                cancelled.append(True)
        if stage == "download" and request.method == "POST":
            await asyncio.sleep(0.06)
            return sdk_httpx.Response(
                200,
                stream=sdk_httpx.ByteStream(
                    json.dumps({"data": [{"url": "https://cdn.example/image"}]}).encode()
                ),
            )
        response_type = sdk_httpx.Response if request.method == "POST" else httpx.Response
        return response_type(200, stream=stream)

    monkeypatch.setattr(
        "app.providers.transport._make_download_transport",
        lambda: httpx.MockTransport(handler),
    )
    monkeypatch.setattr(
        "app.providers.sdk._make_transport", lambda: sdk_httpx.MockTransport(handler)
    )
    monkeypatch.setattr("app.providers.transport._public_address", lambda _url: "8.8.8.8")
    started = monotonic()
    with pytest.raises(ProviderUncertain):
        generate_images(
            "openai",
            base_url="https://gateway.example/v1",
            api_key="test-key",
            model="test-image",
            prompt="超时测试",
            size="auto",
            timeout_seconds=0.1,
        )
    assert monotonic() - started < 0.5
    assert calls == (["POST", "GET"] if stage == "download" else ["POST"])
    assert cancelled if stage == "headers" else stream.closed


def test_timeout_settings_have_defaults_and_validate_explicit_values():
    """配置只有一个来源；非法时限在启动阶段报错，不能退化为无限等待。"""
    from pydantic import ValidationError

    settings = Settings(_env_file=None)
    assert settings.generation_timeout_seconds == settings.queue_timeout_seconds == 600
    for value in [0, -1, 3601]:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, generation_timeout_seconds=value)


def test_gateway_error_inside_http_200_is_not_a_success(monkeypatch, caplog):
    """网关先发心跳后报错时展示具体错误描述，日志仍只记录安全分类。"""
    monkeypatch.setattr(
        "app.providers.sdk._make_transport",
        lambda: sdk_httpx.MockTransport(
            lambda _request: sdk_httpx.Response(
                200,
                stream=sdk_httpx.ByteStream(
                    b'{"error":{"message":"PRIVATE","code":"internal_server_error"}}'
                ),
            )
        ),
    )
    with pytest.raises(ProviderUncertain) as exc:
        generate_images(
            "openai",
            base_url="https://gateway.example/v1",
            api_key="test-key",
            model="test-image",
            prompt="错误测试",
            size="auto",
        )
    assert "HTTP 200" in exc.value.message and "PRIVATE" in exc.value.message
    assert "internal_server_error" in exc.value.message
    assert "PRIVATE" not in caplog.text
    failures = [r for r in caplog.records if getattr(r, "event", "") == "provider.http_failed"]
    assert len(failures) == 1 and failures[0].fields["reason"] == "upstream_error_payload"


@pytest.mark.parametrize("stage", ["request", "download"])
def test_slow_system_dns_does_not_delay_timeout_or_send_a_late_request(monkeypatch, stage):
    """系统 DNS 不能强制中断，但超时必须先返回，迟到的解析结果不能发起 HTTP。"""
    entered, release, finished = Event(), Event(), Event()
    calls = []

    def slow_dns(*_args, **_kwargs):
        entered.set()
        try:
            release.wait(2)
            return []
        finally:
            finished.set()

    monkeypatch.setattr("socket.getaddrinfo", slow_dns)
    if stage == "download":

        def handler(request):
            calls.append(request.method)
            return sdk_httpx.Response(
                200,
                stream=sdk_httpx.ByteStream(b'{"data":[{"url":"https://cdn.example/image"}]}'),
            )

        monkeypatch.setattr(
            "app.providers.sdk._make_transport",
            lambda: sdk_httpx.MockTransport(handler),
        )
    started = monotonic()
    try:
        with pytest.raises(ProviderUncertain):
            generate_images(
                "openai",
                base_url="https://gateway.example/v1",
                api_key="test-key",
                model="test-image",
                prompt="DNS 超时",
                size="auto",
                timeout_seconds=0.1,
            )
        assert entered.is_set() and not finished.is_set()
        assert monotonic() - started < 0.5
    finally:
        release.set()
        assert finished.wait(1)
    assert calls == (["POST"] if stage == "download" else [])
