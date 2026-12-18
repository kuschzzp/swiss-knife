"""动态配置、现代配方及任务模板长期媒体的隔离回归测试。"""

from datetime import timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import func, select
from support import csrf, login_admin, register_member

from app.generation.execution import mark_finished
from app.generation.retention import clean_expired_jobs, clean_stale_jobs
from app.media.files import asset_path, reference_paths, write_private_file
from app.persistence.database import utc_now
from app.persistence.models import GeneratedAsset, Job, PromptTemplate, SystemConfig, User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database, schema_revision


def png(color):
    output = BytesIO()
    Image.new("RGB", (12, 8), color).save(output, "PNG")
    return output.getvalue()


def make_job(client, *, references=0, status="succeeded"):
    factory = client.app.state.session_factory
    root = client.app.state.settings.media_root
    now = utc_now()
    with factory.begin() as db:
        user = db.scalar(select(User).where(User.is_superuser.is_(True)))
        job = Job(
            id=uuid4(),
            request_id=uuid4(),
            user_id=user.id,
            model_id=1,
            model_name="测试模型",
            upstream_model="image-a",
            prompt="蓝色杯子",
            size="1024x1024",
            count=2,
            quota_date=now.date(),
            quota_exempt=True,
            status=status,
            finished_at=now,
            expires_at=now + timedelta(days=7),
            created_at=now - timedelta(hours=2),
            started_at=now - timedelta(hours=2),
            reference_images=[{"extension": "png", "digest": str(i)} for i in range(references)],
        )
        db.add(job)
        db.flush()
        for position, color in enumerate(("red", "blue")):
            image = GeneratedAsset(
                id=uuid4(),
                job_id=job.id,
                position=position,
                extension="png",
                content_type="image/png",
            )
            db.add(image)
            write_private_file(asset_path(root, image), png(color))
        for i, path in enumerate(reference_paths(root, job)):
            write_private_file(path, png((i, 100, 120)))
        return job


def publish(client, job, **changes):
    return client.post(
        f"/api/admin/jobs/{job.id}/template/",
        headers=csrf(client),
        json={
            "name": "公共测试模板",
            "category": "测试",
            "prompt": job.prompt,
            **changes,
        },
    )


def test_system_config_defaults_validation_conflict_and_live_retention(client):
    login_admin(client)
    assert client.get("/api/admin/system/").json() == {
        "image_retention_days": 7,
        "login_captcha_enabled": True,
        "register_captcha_enabled": True,
        "version": 1,
    }
    finished = make_job(client)
    running = make_job(client, status="running")
    queued = make_job(client, status="queued")
    response = client.put(
        "/api/admin/system/",
        headers=csrf(client),
        json={
            "image_retention_days": 19,
            "expected_version": 1,
        },
    )
    assert response.status_code == 200 and response.json()["version"] == 2
    assert client.get("/api/session/").json()["settings"]["image_retention_days"] == 19
    assert (
        client.put(
            "/api/admin/system/",
            headers=csrf(client),
            json={
                "image_retention_days": 2,
                "expected_version": 1,
            },
        ).status_code
        == 409
    )
    for days in (0, 366, 1.5, True):
        assert (
            client.put(
                "/api/admin/system/",
                headers=csrf(client),
                json={
                    "image_retention_days": days,
                    "expected_version": 2,
                },
            ).status_code
            == 422
        )
    assert (
        client.put(
            "/api/admin/system/",
            json={
                "image_retention_days": 2,
                "expected_version": 2,
            },
        ).status_code
        == 403
    )
    factory = client.app.state.session_factory
    assert mark_finished(factory, running, Job.Status.FAILED)
    now = utc_now()
    clean_stale_jobs(factory, client.app.state.settings.media_root, now)
    with factory() as db:
        for identifier in (running.id, queued.id):
            row = db.get(Job, identifier)
            assert row.expires_at - row.finished_at == timedelta(days=19)
        assert db.get(Job, finished.id).expires_at == finished.expires_at
    bootstrap_database(factory.kw["bind"], client.app.state.settings)
    assert client.get("/api/admin/system/").json()["image_retention_days"] == 19


def test_recipe_saves_all_modern_options_and_sixteen_references_requirement(client):
    login_admin(client)
    options = {
        "model": "1",
        "size": "auto",
        "count": 2,
        "quality": "max",
        "background": "transparent",
        "output_format": "webp",
        "output_compression": 73,
        "complexity": "high",
        "moderation": "low",
        "input_fidelity": "high",
    }
    response = client.post(
        "/api/library/recipes/",
        headers=csrf(client),
        json={
            "name": "完整配方",
            "prompt": "产品图",
            "options": options,
            "required_reference_count": 16,
            "requires_reference": True,
            "reference_descriptions": [str(i) for i in range(16)],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["options"] == options
    assert client.get(f"/api/library/recipes/{response.json()['id']}/").json()["options"] == options


@pytest.mark.parametrize("references", [0, 2, 16])
def test_published_template_survives_original_cleanup_and_preserves_order(client, references):
    login_admin(client)
    job = make_job(client, references=references)
    response = publish(client, job)
    assert response.status_code == 200, response.text
    template = response.json()
    assert template["requires_reference"] == bool(references)
    assert template["reference_count"] == references
    assert publish(client, job).json()["id"] == template["id"]
    root = client.app.state.settings.media_root
    assert len(list((root / "templates").iterdir())) == 2 + references
    with client.app.state.session_factory.begin() as db:
        row = db.get(Job, job.id)
        row.expires_at = utc_now() - timedelta(seconds=1)
        db.flush()
        clean_expired_jobs(db, root, utc_now())
    assert not (root / "jobs" / str(job.id)).exists()
    assert register_member(client, "template-reader").status_code == 201
    assert client.get("/api/admin/system/").status_code == 403
    assert publish(client, job).status_code == 403
    item_id = f"admin-template:{template['id']}"
    item = client.get(f"/api/library/items/{item_id}/").json()
    assert len(item["images"]) == 2 and len(item["reference_images"]) == references
    for image, color in zip(item["images"], ("red", "blue")):
        assert client.get(image["url"]).content == png(color)
    for i, image in enumerate(item["reference_images"]):
        assert client.get(image["url"]).content == png((i, 100, 120))
        result = client.post(f"/api/library/items/{item_id}/references/{i}/", headers=csrf(client))
        assert result.status_code == 200 and result.content == png((i, 100, 120))
    login_admin(client)
    # 素材页仍可编辑，且同步不会丢失长期图片。
    result = client.put(
        f"/api/admin/library/items/{item_id}/",
        headers=csrf(client),
        json={"description": "长期模板"},
    )
    assert result.status_code == 200, result.text
    assert len(result.json()["images"]) == 2
    assert (
        client.delete(f"/api/admin/templates/{template['id']}/", headers=csrf(client)).status_code
        == 204
    )
    assert not list((root / "templates").iterdir())
    assert client.get(item["images"][0]["url"]).status_code == 404


def test_template_missing_reference_compensates_partial_copies(client):
    login_admin(client)
    job = make_job(client, references=2)
    root = client.app.state.settings.media_root
    reference_paths(root, job)[1].unlink()
    response = publish(client, job)
    assert response.status_code == 409
    assert not list((root / "templates").iterdir())
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(PromptTemplate)) == 0


def test_template_visibility_and_filtered_reference_identity(client):
    login_admin(client)
    job = make_job(client, references=2)
    template = publish(client, job).json()
    item_id = f"admin-template:{template['id']}"
    item_url = f"/api/admin/library/items/{item_id}/"
    item = client.get(item_url).json()
    reference_urls = [image["url"] for image in item["reference_images"]]
    # 首张参考图被用作封面时不再展示为输入，剩余参考图仍应按 URL 正确读取。
    assert (
        client.put(
            item_url, headers=csrf(client), json={"cover_url": reference_urls[0]}
        ).status_code
        == 200
    )
    assert register_member(client, "visibility-reader").status_code == 201
    reference_route = f"/api/library/items/{item_id}/references/0/"
    assert client.post(reference_route, headers=csrf(client)).content == png((1, 100, 120))
    assert (
        client.post(reference_route.replace("/0/", "/1/"), headers=csrf(client)).status_code == 404
    )
    login_admin(client)
    assert client.put(item_url, headers=csrf(client), json={"status": "hidden"}).status_code == 200
    register_member(client, "hidden-reader")
    assert client.get(f"/api/library/items/{item_id}/").status_code == 404
    for image in [*item["images"], *item["reference_images"]]:
        assert client.get(image["url"]).status_code == 404
    assert client.post(reference_route, headers=csrf(client)).status_code == 404
    login_admin(client)
    assert (
        client.put(item_url, headers=csrf(client), json={"status": "published"}).status_code == 200
    )
    assert (
        client.put(
            f"/api/admin/templates/{template['id']}/",
            headers=csrf(client),
            json={
                "name": template["name"],
                "category": template["category"],
                "prompt": template["prompt"],
                "requires_reference": True,
                "enabled": False,
            },
        ).status_code
        == 200
    )
    register_member(client, "disabled-reader")
    assert client.get(item["images"][0]["url"]).status_code == 404
    assert client.post(reference_route, headers=csrf(client)).status_code == 404


@pytest.mark.parametrize("state", ["queued", "failed", "expired", "deleted"])
def test_unpublishable_tasks_do_not_copy_files(client, state):
    login_admin(client)
    job = make_job(client, status=state if state in {"queued", "failed"} else "succeeded")
    with client.app.state.session_factory.begin() as db:
        row = db.get(Job, job.id)
        if state == "expired":
            row.expires_at = utc_now() - timedelta(seconds=1)
        elif state == "deleted":
            row.deleted_at = utc_now()
    response = publish(client, job)
    assert response.status_code == (409 if state in {"queued", "failed"} else 404)
    assert not list((client.app.state.settings.media_root / "templates").glob("*"))


def test_template_write_failure_compensates_and_can_retry(client, monkeypatch):
    login_admin(client)
    job = make_job(client)
    from app.admin.services import job_templates

    original = job_templates.write_private_file
    calls = 0

    def fail_second(path, data):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("disk full")
        original(path, data)

    monkeypatch.setattr(job_templates, "write_private_file", fail_second)
    assert publish(client, job).status_code == 503
    assert not list((client.app.state.settings.media_root / "templates").iterdir())
    monkeypatch.setattr(job_templates, "write_private_file", original)
    assert publish(client, job).status_code == 200


def test_revision_thirteen_upgrade_preserves_templates_and_expiration(client):
    login_admin(client)
    job = make_job(client)
    response = client.post(
        "/api/admin/templates/",
        headers=csrf(client),
        json={
            "name": "旧模板",
            "category": "测试",
            "prompt": "原始提示词",
            "requires_reference": False,
            "enabled": True,
        },
    )
    assert response.status_code == 201, response.text
    identifier = response.json()["id"]
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE system_config")
        connection.exec_driver_sql(
            "CREATE TABLE old_templates ("
            "id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE, "
            "category VARCHAR(60) NOT NULL, prompt TEXT NOT NULL, "
            "requires_reference BOOLEAN NOT NULL, enabled BOOLEAN NOT NULL, "
            "\"order\" INTEGER NOT NULL, example_image VARCHAR(100) NOT NULL DEFAULT '')"
        )
        connection.exec_driver_sql(
            "INSERT INTO old_templates "
            'SELECT id, name, category, prompt, requires_reference, enabled, "order", example_image '
            "FROM prompt_templates"
        )
        connection.exec_driver_sql("DROP TABLE prompt_templates")
        connection.exec_driver_sql("ALTER TABLE old_templates RENAME TO prompt_templates")
        connection.exec_driver_sql("UPDATE studio_schema_revision SET version = 13 WHERE id = 1")
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        assert db.get(SystemConfig, 1).image_retention_days == 7
        template = db.get(PromptTemplate, identifier)
        assert template.prompt == "原始提示词"
        assert template.result_images == [] and template.reference_images == []
        assert template.source_job_id is None
        assert db.get(Job, job.id).expires_at == job.expires_at
        assert db.scalar(select(schema_revision.c.version)) == SCHEMA_VERSION
