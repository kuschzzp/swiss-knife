"""生成生命周期回归：没有图片即失败，释放额度，仅用户手动重试才重新提交。"""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from support import create_channel, csrf, login_admin, register_member

from app.generation.execution import clean_storage, process_next_job
from app.persistence.database import utc_now
from app.persistence.models import DailyUsage, Job
from app.providers import ProviderError, ProviderUncertain


def queued_member_job(client):
    """通过真实 HTTP 提交建立隔离任务，确保覆盖原路由、兼容导出和新应用模块。"""
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/",
        headers=csrf(client),
        json={
            "channel_id": channel["id"],
            "upstream_model": "test-lifecycle",
            "name": "生命周期模型",
            "sizes": ["1024x1024"],
            "max_images": 1,
            "supports_reference": False,
        },
    )
    assert model.status_code == 201
    account = register_member(
        client,
        **{
            "username": "lifecycle-member",
            "password": "lifecycle-test-password",
        },
    )
    assert account.status_code == 201
    response = client.post(
        "/api/jobs/",
        headers=csrf(client),
        data={
            "model": model.json()["id"],
            "request_id": str(uuid4()),
            "prompt": "生命周期测试画面",
            "size": "1024x1024",
            "count": 1,
        },
    )
    assert response.status_code == 202
    return response.json()


@pytest.mark.parametrize(
    ("failure", "status", "reserved"),
    [
        (ProviderError, "failed", 0),
        (ProviderUncertain, "failed", 0),
        (RuntimeError, "failed", 0),
    ],
)
def test_all_failures_release_quota_and_never_retry_automatically(
    client, monkeypatch, failure, status, reserved
):
    """上游拒绝、超时与未知异常均失败退额，旧任务不会被 Worker 自动再次领取。"""
    queued = queued_member_job(client)
    calls = []

    def fail_provider(*args, **kwargs):
        calls.append(True)
        raise failure("测试中的上游错误")

    monkeypatch.setattr("app.generation.execution.generate_images", fail_provider)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    assert not process_next_job(factory, settings)
    assert len(calls) == 1
    result = client.get(f"/api/jobs/{queued['id']}/").json()
    assert result["status"] == status and result["images"] == []
    if failure in (ProviderError, ProviderUncertain):
        assert result["error"] == "测试中的上游错误"
    assert result["expires_at"] is not None
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50 - reserved
    with factory() as db:
        usages = list(db.scalars(select(DailyUsage)))
        assert len(usages) == 2
        assert all((usage.used, usage.reserved) == (0, reserved) for usage in usages)


def test_expired_record_is_retained_when_media_removal_fails(client, monkeypatch):
    """媒体删不掉时必须保留任务引用，恢复文件系统后才能一起完成清理。"""
    queued = queued_member_job(client)
    job_id = UUID(queued["id"])
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        job = db.get(Job, job_id)
        job.status = Job.Status.FAILED
        job.expires_at = utc_now() - timedelta(days=1)
    directory = settings.media_root / "jobs" / str(job_id)
    directory.mkdir(parents=True)
    (directory / "cleanup-marker.txt").write_text("private image placeholder")
    with monkeypatch.context() as failed_fs:
        failed_fs.setattr("app.generation.retention.remove_directory", lambda path: False)
        clean_storage(factory, settings)
    with factory() as db:
        assert db.get(Job, job_id) is not None
    assert directory.is_dir()
    clean_storage(factory, settings)
    with factory() as db:
        assert db.get(Job, job_id) is None
    assert not directory.exists()


@pytest.mark.parametrize("invalid_output", ["empty", "invalid_format", "invalid_object"])
def test_no_saved_image_finishes_failed_and_releases_quota(client, monkeypatch, invalid_output):
    """上游无图或保存前异常不能留下待确认状态与永久预留。"""
    queued = queued_member_job(client)
    from app.providers import GeneratedImage

    # 分别模拟空结果、非法格式及适配器返回对象错误，都必须立即收敛为失败。
    output = {
        "empty": [],
        "invalid_format": [GeneratedImage(b"image", "application/octet-stream", "exe")],
        "invalid_object": [object()],
    }[invalid_output]
    monkeypatch.setattr("app.generation.execution.generate_images", lambda *a, **kw: output)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    result = client.get(f"/api/jobs/{queued['id']}/").json()
    assert result["status"] == "failed" and result["images"] == []
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


@pytest.mark.parametrize("late_stage", ["provider", "storage"])
def test_result_arriving_after_deadline_is_failed_and_output_is_removed(
    client, monkeypatch, late_stage
):
    """上游迟到和写盘超时都不能越过十分钟限制，已写但未接受的图片必须删除。"""
    from app.generation import execution
    from app.providers import GeneratedImage

    queued = queued_member_job(client)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    clock = [utc_now()]
    monkeypatch.setattr(execution, "utc_now", lambda: clock[0])

    def delayed_result(*_args, **_kwargs):
        if late_stage == "provider":
            clock[0] += timedelta(seconds=settings.generation_timeout_seconds + 1)
        return [GeneratedImage(b"test-image", "image/png", "png")]

    original_write = execution.write_private_file

    def delayed_write(path, data):
        original_write(path, data)
        if late_stage == "storage":
            clock[0] += timedelta(seconds=settings.generation_timeout_seconds + 1)

    monkeypatch.setattr(execution, "generate_images", delayed_result)
    monkeypatch.setattr(execution, "write_private_file", delayed_write)
    assert process_next_job(factory, settings)
    result = client.get(f"/api/jobs/{queued['id']}/").json()
    assert result["status"] == "failed" and "超时" in result["error"]
    assert result["images"] == []
    assert not list(settings.media_root.glob("jobs/*/*.png"))
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50
