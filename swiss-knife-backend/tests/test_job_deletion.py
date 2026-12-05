"""生成记录删除回归：归属、物理文件、图片元数据及额度必须一致。"""

from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import func, select
from support import create_channel, csrf, login_admin, model_payload, register_member

from app.generation.execution import process_next_job
from app.media.files import job_directory, reference_paths, write_private_file
from app.persistence.database import utc_now
from app.persistence.models import GeneratedAsset, Job
from app.providers import GeneratedImage, ProviderError


def png():
    output = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(output, "PNG")
    return output.getvalue()


def submit(client, *, count=1, reference=False):
    """用真实认证/上传流程建立独立普通用户任务，不访问外部生图接口。"""
    login_admin(client)
    channel = create_channel(client)
    model = client.post(
        "/api/admin/models/",
        headers=csrf(client),
        json=model_payload(channel["id"], max_images=2, supports_reference=True),
    )
    assert model.status_code == 201
    assert register_member(client, "deletion-member").status_code == 201
    response = client.post(
        "/api/jobs/",
        headers=csrf(client),
        data={
            "model": model.json()["id"],
            "request_id": str(uuid4()),
            "prompt": "删除功能测试",
            "size": "1024x1024",
            "count": count,
        },
        files=[("references", ("reference.png", png(), "image/png"))] if reference else [],
    )
    assert response.status_code == 202
    return UUID(response.json()["id"])


def delete(client, job_id):
    return client.delete(f"/api/jobs/{job_id}/", headers=csrf(client))


def test_delete_record_removes_all_generated_images_and_preserves_used_quota(client, monkeypatch):
    job_id = submit(client, count=2)
    monkeypatch.setattr(
        "app.generation.execution.generate_images",
        lambda *_args, **_kwargs: [GeneratedImage(png(), "image/png", "png")] * 2,
    )
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert process_next_job(factory, settings)
    record = client.get(f"/api/jobs/{job_id}/").json()
    assert len(record["images"]) == 2
    directory = job_directory(settings.media_root, job_id)
    assert len(list(directory.glob("*.png"))) == 2
    unrelated = settings.media_root / "personal-assets" / "keep.png"
    write_private_file(unrelated, png())
    with factory() as db:
        original_request_id = db.get(Job, job_id).request_id
    assert delete(client, job_id).status_code == 204
    assert not directory.exists() and unrelated.is_file()
    with factory() as db:
        job = db.get(Job, job_id)
        assert job is not None and job.deleted_at is not None
        assert job.prompt == "" and job.request_id != original_request_id
        # 图片元数据保留用于运营统计，实际文件已随目录删除。
        assert db.scalar(select(func.count()).select_from(GeneratedAsset)) == 2
    assert client.get(f"/api/jobs/{job_id}/").status_code == 404
    assert all(client.get(image["url"]).status_code == 404 for image in record["images"])
    assert client.get("/api/jobs/").json()["items"] == []
    assert client.get("/api/session/").json()["quota"]["remaining"] == 48
    assert delete(client, job_id).status_code == 404
    login_admin(client)
    dashboard = client.get("/api/admin/dashboard/").json()
    assert dashboard["succeeded_today"] == 1
    assert dashboard["trend"][-1]["succeeded"] == 1
    assert dashboard["total_images"] == 2
    # 用户删除后任务不再出现在后台任务列表，但匿名统计继续保留。
    assert client.get("/api/admin/jobs/").json()["total"] == 0


def test_delete_queued_task_cancels_it_deletes_references_and_refunds_once(client):
    job_id = submit(client, reference=True)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    assert client.get("/api/session/").json()["quota"]["remaining"] == 49
    assert delete(client, job_id).status_code == 204
    assert not job_directory(settings.media_root, job_id).exists()
    # 排队任务没有生成结果，取消后不保留统计行。
    with factory() as db:
        assert db.get(Job, job_id) is None
    assert not process_next_job(factory, settings)
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50
    assert delete(client, job_id).status_code == 404
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


def test_failed_task_deletion_also_removes_preserved_reference_images(client, monkeypatch):
    job_id = submit(client, reference=True)
    factory, settings = client.app.state.session_factory, client.app.state.settings

    def fail(*_args, **_kwargs):
        raise ProviderError("测试失败")

    monkeypatch.setattr("app.generation.execution.generate_images", fail)
    assert process_next_job(factory, settings)
    with factory() as db:
        paths = reference_paths(settings.media_root, db.get(Job, job_id))
        assert paths and all(path.exists() for path in paths)
    assert delete(client, job_id).status_code == 204
    assert not job_directory(settings.media_root, job_id).exists()
    with factory() as db:
        job = db.get(Job, job_id)
        assert job is not None and job.deleted_at is not None
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


def test_deleting_failed_record_keeps_dashboard_failure_statistics(client, monkeypatch):
    """删除失败记录只移除个人内容，运营概览的失败数和趋势不能随之消失。"""
    job_id = submit(client, reference=True)
    factory, settings = client.app.state.session_factory, client.app.state.settings

    def fail(*_args, **_kwargs):
        raise ProviderError("测试失败")

    monkeypatch.setattr("app.generation.execution.generate_images", fail)
    assert process_next_job(factory, settings)
    assert delete(client, job_id).status_code == 204
    assert client.get(f"/api/jobs/{job_id}/").status_code == 404

    login_admin(client)
    dashboard = client.get("/api/admin/dashboard/").json()
    assert dashboard["failed_today"] == 1
    assert dashboard["trend"][-1]["failed"] == 1
    statuses = {row["status"]: row["count"] for row in dashboard["statuses"]}
    assert statuses["failed"] == 1
    assert client.get("/api/admin/jobs/").json()["total"] == 0
    assert client.get(f"/api/admin/jobs/{job_id}/").status_code == 404


def test_running_task_cannot_be_deleted_while_worker_uses_its_files(client):
    job_id = submit(client, reference=True)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        job = db.get(Job, job_id)
        job.status, job.started_at = Job.Status.RUNNING, utc_now()
    response = delete(client, job_id)
    assert response.status_code == 409 and "正在生成" in response.json()["error"]
    assert job_directory(settings.media_root, job_id).is_dir()
    assert client.get(f"/api/jobs/{job_id}/").json()["status"] == "running"
    assert client.get("/api/session/").json()["quota"]["remaining"] == 49


def test_delete_requires_csrf_and_current_user_ownership(client):
    job_id = submit(client, reference=True)
    directory = job_directory(client.app.state.settings.media_root, job_id)
    assert client.delete(f"/api/jobs/{job_id}/").status_code == 403
    assert register_member(client, "another-deletion-member").status_code == 201
    assert delete(client, job_id).status_code == 404
    login_admin(client)
    assert delete(client, job_id).status_code == 404
    assert directory.is_dir()
    with client.app.state.session_factory() as db:
        assert db.get(Job, job_id) is not None


def test_filesystem_failure_preserves_record_and_reserved_quota_for_retry(client, monkeypatch):
    job_id = submit(client, reference=True)
    directory = job_directory(client.app.state.settings.media_root, job_id)
    with monkeypatch.context() as blocked:
        blocked.setattr("app.generation.deletion.remove_directory", lambda _path: False)
        assert delete(client, job_id).status_code == 503
    assert directory.is_dir()
    assert client.get(f"/api/jobs/{job_id}/").status_code == 200
    assert client.get("/api/session/").json()["quota"]["remaining"] == 49
    assert delete(client, job_id).status_code == 204
    assert not directory.exists()
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50


def test_deleting_record_with_already_missing_files_still_succeeds(client):
    job_id = submit(client)
    assert delete(client, job_id).status_code == 204
