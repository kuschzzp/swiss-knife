"""控制台日志的业务边界：任务关联、计费分类、HTTP原因和敏感输入不得进入输出。"""

import json
import logging
from io import BytesIO
from uuid import uuid4

import httpx2 as httpx
import pytest
from PIL import Image
from support import create_channel, csrf, login_admin, model_payload, submit

from app.core.logging import ConsoleFormatter
from app.generation.execution import clean_storage, process_next_job
from app.providers import GeneratedImage, ProviderError, ProviderUncertain, generate_images


def event_records(caplog, event):
    """读取结构化事件，避免把日志显示格式写死在业务回归中。"""
    return [record for record in caplog.records if getattr(record, "event", None) == event]


def rendered(caplog):
    """使用实际控制台格式渲染，不依赖pytest自己的异常文本格式。"""
    formatter = ConsoleFormatter(log_format="json")
    return "\n".join(formatter.format(record) for record in caplog.records)


def test_submission_reuse_and_worker_logs_share_job_id_without_prompt(client, monkeypatch, caplog):
    """重复提交只产生一个任务，上游只调用一次；任务日志可凭同一编号串起处理全过程。"""
    caplog.set_level(logging.INFO)
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/", headers=csrf(client), json=model_payload(channel["id"])
    )
    assert model.status_code == 201
    prompt = "PRIVATE_USER_PROMPT_SHOULD_NOT_APPEAR"
    result, fields = submit(client, model.json()["id"], prompt=prompt)
    again = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert again.status_code == 200 and again.json()["id"] == result["id"]
    output = BytesIO()
    Image.new("RGB", (4, 4)).save(output, "PNG")
    calls = []

    def offline_generation(*_args, **_kwargs):
        calls.append(True)
        return [GeneratedImage(output.getvalue(), "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", offline_generation)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    assert not process_next_job(factory, settings)
    assert calls == [True]
    for event in [
        "job.queued",
        "job.reused",
        "job.claimed",
        "job.processing_started",
        "job.settled",
    ]:
        records = event_records(caplog, event)
        assert len(records) == 1
        identifiers = {**getattr(records[0], "log_context", {}), **records[0].fields}
        assert identifiers["job_id"] == result["id"]
    settled = event_records(caplog, "job.settled")[0].fields
    assert settled["status"] == "succeeded" and settled["generated_count"] == 1
    assert settled["quota_settlement"] == "settled"
    assert prompt not in rendered(caplog)
    assert "test-private-key" not in rendered(caplog)


@pytest.mark.parametrize(
    ("status", "reason", "exception"),
    [
        (401, "authentication_failed", ProviderError),
        (429, "rate_limited", ProviderError),
        (503, "upstream_server_error", ProviderUncertain),
    ],
)
def test_upstream_failure_logs_http_reason_without_raw_response(
    monkeypatch, caplog, status, reason, exception
):
    """错误原因与HTTP码可查，任意响应体、基础地址中的私密路径和认证字段不被回显。"""
    caplog.set_level(logging.INFO)
    requests = []
    private = "PRIVATE_UPSTREAM_RESPONSE_" + str(uuid4())

    def handler(request):
        requests.append(request)
        return httpx.Response(
            status,
            headers={"Content-Type": "application/json"},
            stream=httpx.ByteStream(json.dumps({"error": {"message": private}}).encode()),
        )

    monkeypatch.setattr("app.providers.sdk._make_transport", lambda: httpx.MockTransport(handler))
    with pytest.raises(exception):
        generate_images(
            "openai",
            base_url="https://provider.test/private-path-secret/v1",
            api_key="private-provider-api-key",
            model="offline-image",
            prompt="private prompt",
            size="1024x1024",
        )
    assert len(requests) == 1
    entries = event_records(caplog, "provider.http_failed")
    assert len(entries) == 1
    assert entries[0].fields["reason"] == reason
    assert entries[0].fields["upstream_status"] == status
    assert entries[0].fields["uncertain"] is (exception is ProviderUncertain)
    text = rendered(caplog)
    assert private not in text and "private-path-secret" not in text
    assert "private-provider-api-key" not in text and "private prompt" not in text


def test_idle_cleanup_is_quiet_at_info(client, caplog):
    """没有清理工作的轮询不会每分钟输出INFO，便于找到真正的任务和故障。"""
    caplog.set_level(logging.INFO)
    caplog.clear()
    clean_storage(client.app.state.session_factory, client.app.state.settings)
    assert not [
        record for record in caplog.records if getattr(record, "event", "").startswith("cleanup.")
    ]


def test_catalog_logs_keep_channel_and_request_identifiers(client, monkeypatch, caplog):
    """管理员拉模型时能定位渠道，无需把带私密路径的base_url写进日志。"""
    caplog.set_level(logging.INFO)
    login_admin(client)
    channel = create_channel(client)

    def offline_catalog(*_args):
        from app.core.logging import log_event

        log_event(
            logging.getLogger("app.providers.catalog"), logging.INFO, "test.catalog", "读取模型目录"
        )
        return {"models": [], "source": "remote", "notice": "test"}

    monkeypatch.setattr("app.admin.services.channels.discover_catalog", offline_catalog)
    response = client.post(f"/api/admin/channels/{channel['id']}/discover/", headers=csrf(client))
    assert response.status_code == 200
    record = event_records(caplog, "test.catalog")[0]
    assert record.log_context["channel_id"] == channel["id"]
    assert record.log_context["request_id"] == response.headers["X-Request-ID"]
