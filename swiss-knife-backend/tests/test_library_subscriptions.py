"""订阅关键行为回归：隐藏持久、失败保留、来源隔离及安全的按需参考图。"""

import json
from datetime import timedelta
from io import BytesIO

import httpx
import pytest
from PIL import Image
from sqlalchemy import select, update
from support import csrf, login_admin

from app.library.models import CatalogItem, LibrarySource
from app.library.sources import claim_sync, sync_due_sources
from app.library.subscriptions import parse_document
from app.persistence.database import utc_now

ADMIN = "/api/admin/library"
PUBLIC = "/api/library"


def remote(identifier="remote-1", **changes):
    return {
        "id": identifier,
        "title": "海边人像",
        "prompt": "参考上传照片中的人物，在{{场景}}拍摄人像",
        "coverUrl": "https://example.com/result.png",
        "referenceImageUrls": ["https://example.com/reference.png"],
        "sourceUrl": "https://example.com/original",
        "author": "原作者",
        "tags": ["人像", "柔光"],
        **changes,
    }


def document(*records):
    return json.dumps(records or [remote()], ensure_ascii=False).encode()


def create_source(client, **changes):
    response = client.post(
        ADMIN + "/sources/",
        json={
            "name": "自建素材",
            "url": "https://example.com/prompts.json",
            "homepage": "https://example.com",
            "enabled": True,
            "sync_interval_hours": 24,
            **changes,
        },
        headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


def sync(client, source, monkeypatch, content=None):
    monkeypatch.setattr("app.library.sources.fetch_document", lambda url: content or document())
    response = client.post(ADMIN + f"/sources/{source['id']}/sync/", headers=csrf(client))
    assert response.status_code == 200, response.text
    return response.json()


def test_source_bootstrap_configuration_and_csrf(client):
    assert client.get(ADMIN + "/sources/").status_code == 401
    login_admin(client)
    items = client.get(ADMIN + "/sources/").json()["items"]
    assert len(items) == 7 and all(row["built_in"] for row in items)
    assert all(row["sync_interval_hours"] == 24 and row["item_count"] == 0 for row in items)
    assert client.get(PUBLIC + "/items/").json()["total"] == 0
    assert client.post(ADMIN + "/sources/", json={}).status_code == 403
    for url in ["http://example.com/prompts.json", "https://name:secret@example.com/prompts.json"]:
        assert (
            client.post(
                ADMIN + "/sources/", json={"name": "不安全", "url": url}, headers=csrf(client)
            ).status_code
            == 422
        )
    assert (
        client.delete(ADMIN + f"/sources/{items[0]['id']}/", headers=csrf(client)).status_code
        == 409
    )


def test_sync_automatically_publishes_and_preserves_hidden_items(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    report = sync(client, source, monkeypatch, document(remote(), remote("remote-2")))
    assert report["inserted"] == report["total"] == 2
    assert report["source"]["item_count"] == 2
    rows = client.get(PUBLIC + "/items/").json()["items"]
    item = next(row for row in rows if row["source_id"] == "remote-1")
    assert item["cover_url"].startswith("https://")
    assert item["fields"][0]["key"] == "场景" and item["requires_reference"]
    assert item["reference_images"][0]["url"] == "https://example.com/reference.png"
    path = ADMIN + f"/items/{item['id']}/"
    assert client.put(path, json={"status": "hidden"}, headers=csrf(client)).status_code == 200
    report = sync(client, source, monkeypatch, document(remote(title="新标题"), remote("remote-3")))
    assert (report["inserted"], report["updated"], report["removed"]) == (1, 1, 1)
    assert client.get(path).json()["status"] == "hidden"
    assert client.get(path).json()["title"] == "新标题"
    visible = client.get(PUBLIC + "/items/").json()
    assert visible["total"] == 1 and visible["items"][0]["source_id"] == "remote-3"
    assert client.get(PUBLIC + f"/items/{item['id']}/").status_code == 404
    assert client.put(path, json={"status": "published"}, headers=csrf(client)).status_code == 200
    assert client.get(PUBLIC + "/items/").json()["total"] == 2


def test_failed_or_invalid_snapshot_keeps_last_successful_data(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    sync(client, source, monkeypatch)
    before = client.get(PUBLIC + "/items/").json()
    for content in [b"not-json", b"[]", document(remote(), remote()), document(remote(prompt=""))]:
        monkeypatch.setattr("app.library.sources.fetch_document", lambda url, data=content: data)
        response = client.post(ADMIN + f"/sources/{source['id']}/sync/", headers=csrf(client))
        assert response.status_code == 502
        assert client.get(PUBLIC + "/items/").json() == before
    state = next(
        row for row in client.get(ADMIN + "/sources/").json()["items"] if row["id"] == source["id"]
    )
    assert state["last_synced_at"] and state["last_error"] and not state["syncing"]


def test_source_disable_and_remove_enforce_all_visibility_paths(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    sync(client, source, monkeypatch)
    item = client.get(PUBLIC + "/items/").json()["items"][0]
    assert (
        client.put(PUBLIC + f"/items/{item['id']}/favorite/", headers=csrf(client)).status_code
        == 200
    )
    payload = {key: source[key] for key in ["name", "url", "homepage", "sync_interval_hours"]}
    assert (
        client.put(
            ADMIN + f"/sources/{source['id']}/",
            json={**payload, "enabled": False},
            headers=csrf(client),
        ).status_code
        == 200
    )
    assert client.get(PUBLIC + "/items/?favorites=true").json()["total"] == 0
    assert client.get(PUBLIC + f"/items/{item['id']}/").status_code == 404
    assert (
        client.post(PUBLIC + f"/items/{item['id']}/references/0/", headers=csrf(client)).status_code
        == 404
    )
    assert client.get(ADMIN + "/items/").json()["total"] == 1
    assert (
        client.delete(ADMIN + f"/sources/{source['id']}/", headers=csrf(client)).status_code == 204
    )
    assert client.get(ADMIN + "/items/").json()["total"] == 0


def test_sync_lease_prevents_overlapping_requests_and_recovers_after_expiry(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    factory = client.app.state.session_factory
    with factory() as db:
        claim_sync(db, source["id"])
    assert (
        client.post(ADMIN + f"/sources/{source['id']}/sync/", headers=csrf(client)).status_code
        == 409
    )
    assert (
        client.delete(ADMIN + f"/sources/{source['id']}/", headers=csrf(client)).status_code == 409
    )
    with factory.begin() as db:
        db.execute(
            update(LibrarySource)
            .where(LibrarySource.id == source["id"])
            .values(sync_started_at=utc_now() - timedelta(minutes=6))
        )
    assert sync(client, source, monkeypatch)["total"] == 1


def test_scheduler_skips_disabled_and_manual_sources(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.execute(
            update(LibrarySource).where(LibrarySource.id != source["id"]).values(enabled=False)
        )
    monkeypatch.setattr("app.library.sources.fetch_document", lambda url: document())
    assert sync_due_sources(factory) == 1
    assert sync_due_sources(factory) == 0
    with factory.begin() as db:
        db.execute(
            update(LibrarySource)
            .where(LibrarySource.id == source["id"])
            .values(sync_interval_hours=0, next_sync_at=utc_now() - timedelta(hours=1))
        )
    assert sync_due_sources(factory) == 0


def test_sources_have_independent_record_ids_and_failed_parse_is_atomic(client, monkeypatch):
    login_admin(client)
    first, second = create_source(client), create_source(client, name="第二来源")
    sync(client, first, monkeypatch)
    sync(client, second, monkeypatch)
    with client.app.state.session_factory() as db:
        rows = list(db.scalars(select(CatalogItem)))
        assert len(rows) == 2 and rows[0].id != rows[1].id
    with pytest.raises(ValueError):
        parse_document(document(remote(sourceUrl="javascript:bad")), "source", "来源", "")


def test_reference_download_is_explicit_bounded_and_tied_to_visible_record(client, monkeypatch):
    login_admin(client)
    source = create_source(client)
    sync(client, source, monkeypatch)
    item = client.get(PUBLIC + "/items/").json()["items"][0]
    output = BytesIO()
    Image.new("RGB", (12, 8), "blue").save(output, "PNG")
    downloaded = []

    def fetch_image(url, deadline):
        downloaded.append(str(url))
        return output.getvalue()

    monkeypatch.setattr("app.library.media._download_image", fetch_image)
    path = PUBLIC + f"/items/{item['id']}/references/0/"
    assert client.post(path).status_code == 403
    result = client.post(path, json={"url": "http://127.0.0.1/private"}, headers=csrf(client))
    assert result.status_code == 200 and result.headers["content-type"] == "image/png"
    assert downloaded == ["https://example.com/reference.png"]
    assert (
        client.post(PUBLIC + f"/items/{item['id']}/references/7/", headers=csrf(client)).status_code
        == 404
    )
    monkeypatch.setattr("app.library.media._download_image", lambda *args: b"not an image")
    assert client.post(path, headers=csrf(client)).status_code == 502


def test_builtin_mirror_fallback_uses_one_total_deadline(monkeypatch):
    """原站失败后只访问登记镜像；第二次请求不会重新获得 45 秒预算。"""
    from app.library import subscriptions
    from app.library.source_presets import SOURCE_MIRRORS

    origin, mirror = next(iter(SOURCE_MIRRORS.items()))
    calls = []
    monkeypatch.setattr(subscriptions, "monotonic", lambda: 100.0)

    def fetch(url, deadline):
        calls.append((url, deadline))
        if url == origin:
            raise httpx.ConnectTimeout("offline")
        return document()

    monkeypatch.setattr(subscriptions, "_fetch_document_at", fetch)
    assert subscriptions.fetch_document(origin) == document()
    assert calls == [(origin, 115.0), (mirror, 145.0)]


def test_custom_source_never_uses_an_implicit_mirror(monkeypatch):
    from app.library import subscriptions

    calls = []

    def fetch(url, deadline):
        calls.append(url)
        raise httpx.ConnectTimeout("offline")

    monkeypatch.setattr(subscriptions, "_fetch_document_at", fetch)
    with pytest.raises(httpx.ConnectTimeout):
        subscriptions.fetch_document("https://example.com/private-feed.json")
    assert calls == ["https://example.com/private-feed.json"]


def test_network_fetch_does_not_hold_a_database_transaction(client, monkeypatch):
    """SQLite 所有读取也取得写锁，网络前必须释放事务以免阻塞正常生图。"""
    from app.library.sources import sync_source

    login_admin(client)
    source = create_source(client)
    with client.app.state.session_factory() as db:

        def fetch(url):
            assert not db.in_transaction()
            return document()

        monkeypatch.setattr("app.library.sources.fetch_document", fetch)
        assert sync_source(db, source["id"])["total"] == 1
