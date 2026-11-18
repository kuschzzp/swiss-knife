"""全量素材的实物与归属契约；不能用条目数量或缩略图替代完整源文件校验。"""

import hashlib
import json
from pathlib import Path

from app.library.catalog import seed_catalog
from app.library.models import CatalogItem
from app.library.schemas import CatalogRecord

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "swiss-knife-frontend/public"
LIBRARY = ROOT / "swiss-knife-backend/app/library"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_all_source_material_files_match_declared_hashes_and_git_blobs():
    manifest = load(PUBLIC / "library/manifest.json")
    assert manifest["counts"]["source_resources"] == 908
    unavailable = []
    for entry in manifest["files"]:
        if entry["status"] != "ok":
            unavailable.append(entry)
            continue
        path = PUBLIC / entry["path"].lstrip("/")
        assert path.is_file(), entry["path"]
        data = path.read_bytes()
        assert len(data) == entry["bytes"]
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        if entry.get("git_sha"):
            header = b"blob " + str(len(data)).encode() + b"\0"
            assert hashlib.sha1(header + data).hexdigest() == entry["git_sha"]
        assert path.suffix not in {".js", ".ts", ".jsx", ".html", ".css"}
    assert len(unavailable) == 1
    assert unavailable[0]["evidence"]["original_media_http_status"] == 404
    assert unavailable[0]["evidence"]["official_response"]["__typename"] == "TweetTombstone"
    assert not (PUBLIC / "library/covers").exists()


def test_complete_case_prompts_and_template_variants_are_preserved():
    seeds = [CatalogRecord.model_validate(row) for row in load(LIBRARY / "seeds.json")]
    details = load(LIBRARY / "material-details.json")
    banana = load(PUBLIC / "library/sources/banana/prompts.json")
    gpt = load(PUBLIC / "library/sources/gpt-image/data/cases.json")
    variants = load(PUBLIC / "library/sources/gpt-image/templates.json")
    assert len(seeds) == len(details) == 886
    assert len(banana) == 323 and len(gpt["cases"]) == 541
    for item in seeds:
        actual = details[item.id]["original_prompt"]
        if item.source_name == "Banana Prompt Quicker":
            index = int(item.source_id.split("#")[1]) - 1
            assert actual == banana[index]["prompt"]
        elif item.source_id.startswith("case-"):
            identifier = int(item.source_id.split("-")[1])
            original = next(row for row in gpt["cases"] if row["id"] == identifier)
            assert actual == original["prompt"]
    stored_variants = [
        variant for row in details.values() for variant in row.get("prompt_variants", [])
    ]
    assert len(stored_variants) == len(variants) == 47
    assert sorted(row["original_prompt"] for row in stored_variants) == sorted(
        row["prompt"] for row in variants
    )
    assert sum(len(row["original_prompt"]) > 5000 for row in details.values()) == 8


def test_style_covers_use_exact_case_originals_and_keep_generic_variants_separate():
    details = load(LIBRARY / "material-details.json")
    seeds = {row["id"]: row for row in load(LIBRARY / "seeds.json")}
    styles = load(PUBLIC / "library/sources/gpt-image/data/style-library.json")["templates"]
    cases = {
        row["id"]: row
        for row in load(PUBLIC / "library/sources/gpt-image/data/cases.json")["cases"]
    }
    assert len(styles) == 22
    for style in styles:
        detail = details[f"material-gpt-image-template-{style['id']}"]
        cover = detail["cover_case"]
        case = cases[cover["id"]]
        assert case["image"] == style["cover"]
        assert detail["images"][0]["url"].endswith(case["image"])
        assert cover["original_prompt"] == case["prompt"]
        assert cover["author"] == case["sourceLabel"]
        assert cover["source_url"] == (case["sourceUrl"] or case["githubUrl"])
        assert (
            cover["requires_reference"]
            == seeds[f"material-gpt-image-case-{case['id']}"]["requires_reference"]
        )
    for item in seeds.values():
        assert not item["prompt"].endswith("Additional direction: {{补充要求}}")
        assert all(field["key"] != "补充要求" for field in item["fields"])
    for detail in details.values():
        for variant in detail.get("prompt_variants", []):
            assert not variant["prompt"].endswith("Additional direction: {{补充要求}}")
            assert all(field["key"] != "补充要求" for field in variant["fields"])


def test_material_sources_filters_and_exact_retirement_preserve_admin_items(client):
    # 复用管理员fixture验证新目录真正通过HTTP出现，而非只检查仓库JSON。
    from sqlalchemy import select
    from support import login_admin

    login_admin(client)
    response = client.get("/api/library/items/?source=Banana%20Prompt%20Quicker")
    assert response.status_code == 200
    assert response.json()["total"] == 323
    assert all(row["source_name"] == "Banana Prompt Quicker" for row in response.json()["items"])
    assert all("images" in row and "reference_images" in row for row in response.json()["items"])
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.add(
            CatalogItem(
                id="admin-custom-material",
                title="管理员自加素材",
                category="海报",
                prompt="自定义",
                source_name="自建",
                status="published",
            )
        )
        db.add(
            CatalogItem(
                id="refraction-0-01",
                title="旧示意素材",
                category="人像",
                prompt="旧稿",
                source_name="折光原创",
                status="published",
            )
        )
    with factory.begin() as db:
        seed_catalog(db)
    with factory() as db:
        assert db.get(CatalogItem, "admin-custom-material") is not None
        assert db.get(CatalogItem, "refraction-0-01") is None
        assert (
            len(
                list(
                    db.scalars(
                        select(CatalogItem).where(
                            CatalogItem.source_name == "Banana Prompt Quicker"
                        )
                    )
                )
            )
            == 323
        )
