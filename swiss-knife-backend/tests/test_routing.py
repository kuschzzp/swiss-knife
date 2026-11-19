import uuid
from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select
from support import configure_routes, csrf, login_admin, register_member, submit

from app.generation.execution import process_next_job
from app.persistence.database import utc_now
from app.persistence.models import Channel, GeneratedAsset, ImageModel, Job, PromptTemplate, User
from app.persistence.schema import SCHEMA_VERSION, bootstrap_database, schema_revision
from app.providers import GeneratedImage


def test_shared_model_routes_by_priority_then_natural_channel_name_and_preserves_retry(
    client, monkeypatch
):
    login_admin(client)
    settings = client.app.state.settings
    (ten, model_id), (two, _), (premium, _) = configure_routes(client, settings)
    catalog = client.get("/api/models/").json()
    assert len(catalog) == 1 and catalog[0]["id"] == model_id

    first, fields = submit(client, model_id)
    with client.app.state.session_factory.begin() as db:
        stored = db.get(Job, uuid.UUID(first["id"]))
        assert (stored.model_id, stored.channel_id, stored.channel_name) == (
            model_id,
            premium,
            "premium",
        )
        db.get(Channel, premium).enabled = False

    retry = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert retry.status_code == 200 and retry.json()["id"] == first["id"]
    second, _ = submit(client, model_id)
    with client.app.state.session_factory.begin() as db:
        stored = db.get(Job, uuid.UUID(second["id"]))
        assert stored.channel_id == two and stored.channel_name == "channel2"
        db.get(Channel, ten).priority = 12
        # Complete the earlier jobs so the real worker claims only the next one.
        db.query(Job).update({Job.status: "failed"})
    third, _ = submit(client, model_id)
    calls = []
    output = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(output, "PNG")

    def generate(protocol, **options):
        calls.append((protocol, options["base_url"]))
        return [GeneratedImage(output.getvalue(), "image/png", "png")]

    monkeypatch.setattr("app.generation.execution.generate_images", generate)
    assert process_next_job(client.app.state.session_factory, settings)
    assert calls == [("openai", "https://ten.example/v1")]
    finished = client.get(f"/api/jobs/{third['id']}/").json()
    assert finished["status"] == "succeeded"
    assert finished["duration_seconds"] is not None
    assert finished["started_at"] and finished["finished_at"]


def test_routing_ignores_stale_drawing_metadata_and_old_disabled_model_ids_continue_working(client):
    login_admin(client)
    settings = client.app.state.settings
    (ten, model_id), (two, two_model), (premium, premium_model) = configure_routes(client, settings)
    with client.app.state.session_factory.begin() as db:
        db.get(ImageModel, model_id).enabled = False
        db.get(ImageModel, premium_model).sizes = ["1536x1024"]
        db.get(ImageModel, two_model).max_images = 1
    created, _ = submit(client, model_id)
    with client.app.state.session_factory() as db:
        assert db.get(Job, uuid.UUID(created["id"])).channel_id == premium
    assert (
        client.post(
            "/api/jobs/",
            data={
                "request_id": str(uuid.uuid4()),
                "model": model_id,
                "prompt": "测试",
                "size": "1024x1024",
                "count": 2,
            },
            headers=csrf(client),
        ).status_code
        == 202
    )
    catalog = client.get("/api/models/").json()
    assert len(catalog) == 1
    assert set(catalog[0]["sizes"]) == {"1024x1024", "1536x1024"}


@pytest.mark.parametrize("revision", [1, 2])
def test_previous_migration_preserves_existing_account_configuration_and_jobs(client, revision):
    login_admin(client)
    settings = client.app.state.settings
    configure_routes(client, settings)
    created, _ = submit(client, client.get("/api/models/").json()[0]["id"])
    factory = client.app.state.session_factory
    with factory() as db:
        engine = db.get_bind()
        password_hash = db.scalar(select(User.password_hash).where(User.is_superuser.is_(True)))
    with engine.begin() as connection:
        if revision == 1:
            connection.exec_driver_sql("ALTER TABLE channels DROP COLUMN priority")
            connection.exec_driver_sql("ALTER TABLE prompt_templates DROP COLUMN example_image")
            connection.exec_driver_sql("ALTER TABLE jobs DROP COLUMN channel_name")
        connection.exec_driver_sql("ALTER TABLE image_models DROP COLUMN quality_options")
        connection.exec_driver_sql("ALTER TABLE image_models DROP COLUMN background_options")
        connection.exec_driver_sql("ALTER TABLE jobs DROP COLUMN quality")
        connection.exec_driver_sql("ALTER TABLE jobs DROP COLUMN background")
        connection.exec_driver_sql(
            f"UPDATE studio_schema_revision SET version = {revision} WHERE id = 1"
        )
    bootstrap_database(engine, settings)
    bootstrap_database(engine, settings)
    with factory() as db:
        assert db.scalar(select(schema_revision.c.version)) == SCHEMA_VERSION
        assert (
            db.scalar(select(User.password_hash).where(User.is_superuser.is_(True)))
            == password_hash
        )
        job = db.get(Job, uuid.UUID(created["id"]))
        assert job.channel_name == "premium"
        assert db.get(Channel, job.channel_id).priority == (0 if revision == 1 else 9)
        assert job.quality == job.background == "auto"
        assert all(
            model.quality_options == model.background_options == []
            for model in db.scalars(select(ImageModel))
        )
        assert all(template.example_image == "" for template in db.scalars(select(PromptTemplate)))
    assert all(item["example_image_url"] is None for item in client.get("/api/templates/").json())


def test_admin_can_download_another_users_unexpired_images_but_ordinary_users_cannot(client):
    login_admin(client)
    now = utc_now()
    image_data = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(image_data, "PNG")
    with client.app.state.session_factory.begin() as db:
        other = User(username="other", username_key="other", password_hash="unused")
        db.add(other)
        db.flush()
        job = Job(
            user_id=other.id,
            request_id=uuid.uuid4(),
            model_id=1,
            model_name="Old image",
            upstream_model="image-a",
            prompt="旧图片",
            size="1024x1024",
            count=1,
            quota_date=now.date(),
            status="succeeded",
            expires_at=now + timedelta(days=7),
        )
        db.add(job)
        db.flush()
        asset = GeneratedAsset(
            job_id=job.id,
            position=0,
            extension="png",
            content_type="image/png",
        )
        db.add(asset)
        db.flush()
        from app.media.files import asset_path, write_private_file

        write_private_file(
            asset_path(client.app.state.settings.media_root, asset), image_data.getvalue()
        )
        image_id = asset.id
    assert client.get(f"/api/images/{image_id}/?download=1").content == image_data.getvalue()
    registered = register_member(
        client,
        **{
            "username": "unrelated",
            "password": "test-unrelated-password",
        },
    )
    assert registered.status_code == 201
    assert client.get(f"/api/images/{image_id}/").status_code == 404
