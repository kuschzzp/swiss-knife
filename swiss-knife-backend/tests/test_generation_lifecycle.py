"""生成模块拆分后的生命周期回归：不确定计费不能被当作确定失败重试。"""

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
        (ProviderUncertain, "uncertain", 1),
        (RuntimeError, "uncertain", 1),
    ],
)
def test_failure_classification_preserves_quota_and_never_retries(
    client, monkeypatch, failure, status, reserved
):
    """确定失败归还预留，结果未知继续保留；任一种终态都不会再次领取并计费。"""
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
