"""一键重新生成回归：真实 HTTP、幂等请求、原始输入、参考图与额度一起验证。"""

from datetime import timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import func, select
from support import create_channel, csrf, login_admin, model_payload, register_member

from app.generation.execution import process_next_job
from app.media.files import reference_paths
from app.persistence.database import utc_now
from app.persistence.models import ImageModel, Job
from app.providers import ProviderUncertain


def failed_job(client, monkeypatch, references=()):
    """通过真实上传及执行失败建立原记录；不会调用真实生图服务。"""
    login_admin(client)
    channel = create_channel(client)
    response = client.post(
        "/api/admin/models/",
        headers=csrf(client),
        json=model_payload(channel["id"], supports_reference=True),
    )
    assert response.status_code == 201
    assert register_member(client, "retry-member").status_code == 201
    fields = {
        "request_id": str(uuid4()),
        "model": response.json()["id"],
        "prompt": "原提示词必须原样保留",
        "size": "1024x1024",
        "count": 1,
    }
    created = client.post(
        "/api/jobs/",
        headers=csrf(client),
        data=fields,
        files=[
            ("references", (f"ref-{i}.png", data, "image/png")) for i, data in enumerate(references)
        ],
    )
    assert created.status_code == 202

    def fail(*_args, **_kwargs):
        raise ProviderUncertain("生成超时，请重新生成。")

    monkeypatch.setattr("app.generation.execution.generate_images", fail)
    assert process_next_job(client.app.state.session_factory, client.app.state.settings)
    record = client.get(f"/api/jobs/{created.json()['id']}/").json()
    assert record["status"] == "failed"
    return record


def retry(client, job_id, request_id=None, **kwargs):
    """模拟按钮一次点击，调用独立重试接口而非覆盖原记录。"""
    return client.post(
        f"/api/jobs/{job_id}/retry/",
        headers=csrf(client),
        data={"request_id": str(request_id or uuid4())},
        **kwargs,
    )


def png(color):
    output = BytesIO()
    Image.new("RGB", (8, 8), color).save(output, "PNG")
    return output.getvalue()


def test_retry_creates_new_job_once_and_preserves_original_input(client, monkeypatch):
    source = failed_job(client, monkeypatch)
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50
    request_id = uuid4()
    created = retry(client, source["id"], request_id)
    assert created.status_code == 202
    new = created.json()
    assert new["id"] != source["id"] and new["status"] == "queued"
    for field in ["prompt", "upstream_model", "size", "count", "quality", "background"]:
        assert new[field] == source[field]
    again = retry(client, source["id"], request_id)
    assert again.status_code == 200 and again.json()["id"] == new["id"]
    assert client.get("/api/session/").json()["quota"]["remaining"] == 49
    assert client.get(f"/api/jobs/{source['id']}/").json()["status"] == "failed"
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 2


def test_failed_reference_task_can_retry_with_same_order_and_bytes(client, monkeypatch):
    originals = [png("blue"), png("red")]
    source = failed_job(client, monkeypatch, originals)
    response = retry(client, source["id"])
    assert response.status_code == 202
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory() as db:
        old = db.get(Job, UUID(source["id"]))
        new = db.get(Job, UUID(response.json()["id"]))
        assert [p.read_bytes() for p in reference_paths(settings.media_root, old)] == originals
        assert [p.read_bytes() for p in reference_paths(settings.media_root, new)] == originals
        assert old.reference_digest == new.reference_digest


def test_old_missing_reference_requires_reupload_without_creating_task(client, monkeypatch):
    source = failed_job(client, monkeypatch, [png("blue")])
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory() as db:
        for path in reference_paths(settings.media_root, db.get(Job, UUID(source["id"]))):
            path.unlink()
    response = retry(client, source["id"])
    assert response.status_code == 409 and "参考图" in response.json()["error"]
    assert client.get("/api/session/").json()["quota"]["remaining"] == 50
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 1


@pytest.mark.parametrize("state", ["queued", "running", "succeeded"])
def test_non_failed_task_cannot_retry(client, monkeypatch, state):
    source = failed_job(client, monkeypatch)
    with client.app.state.session_factory.begin() as db:
        db.get(Job, UUID(source["id"])).status = state
    assert retry(client, source["id"]).status_code == 409


def test_retry_rechecks_ownership_expiry_csrf_and_model(client, monkeypatch):
    source = failed_job(client, monkeypatch)
    endpoint = f"/api/jobs/{source['id']}/retry/"
    assert client.post(endpoint, data={"request_id": str(uuid4())}).status_code == 403
    with client.app.state.session_factory.begin() as db:
        db.scalar(select(ImageModel)).enabled = False
    assert retry(client, source["id"]).status_code == 400
    with client.app.state.session_factory.begin() as db:
        db.get(Job, UUID(source["id"])).expires_at = utc_now() - timedelta(seconds=1)
    assert retry(client, source["id"]).status_code == 404


def test_other_user_cannot_retry_an_unexpired_private_task(client, monkeypatch):
    source = failed_job(client, monkeypatch)
    assert register_member(client, "another-member").status_code == 201
    assert retry(client, source["id"]).status_code == 404


def test_retry_replay_does_not_need_original_reference_files_again(client, monkeypatch):
    """首次已复制到新目录，响应丢失重放不能因旧图片缺失而再建任务或失败。"""
    source = failed_job(client, monkeypatch, [png("blue")])
    request_id = uuid4()
    first = retry(client, source["id"], request_id)
    assert first.status_code == 202
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory() as db:
        for path in reference_paths(settings.media_root, db.get(Job, UUID(source["id"]))):
            path.unlink()
    again = retry(client, source["id"], request_id)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]


def test_retry_rejects_other_payload_request_id_and_exhausted_quota(client, monkeypatch):
    from app.persistence.models import DailyUsage

    source = failed_job(client, monkeypatch)
    request_id = uuid4()
    assert retry(client, source["id"], request_id).status_code == 202
    with client.app.state.session_factory.begin() as db:
        new = db.scalar(select(Job).where(Job.request_id == request_id))
        new.prompt = "另一个请求的输入"
        for usage in db.scalars(select(DailyUsage)):
            usage.used = 49
    assert retry(client, source["id"], request_id).status_code == 409
    assert retry(client, source["id"]).status_code == 429
