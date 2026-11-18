import json
from pathlib import Path

import pytest

from app.library.importers import import_document
from app.library.importers.common import parameterize
from app.library.importers.fetch import fetch_snapshot
from app.library.schemas import CatalogRecord


def test_banana_import_is_attributed_draft_deduplicated_and_bounded():
    valid = {
        "title": "Product photo",
        "prompt": 'A bottle {argument name="颜色" default="blue"}',
        "author": "Artist",
        "link": "https://example.com/post",
        "mode": "edit",
    }
    report = import_document(
        "banana",
        json.dumps(
            [
                valid,
                valid,
                {**valid, "author": ""},
                {**valid, "link": "javascript:bad"},
                {**valid, "prompt": "a" * 20001},
            ]
        ),
        "fixture",
    )
    assert len(report["records"]) == 1
    item = CatalogRecord.model_validate(report["records"][0])
    assert item.status == "draft" and item.requires_reference
    assert item.author == "Artist" and item.source_url == "https://example.com/post"
    assert "{{颜色}}" in item.prompt and item.fields[0].default == "blue"
    assert len(report["duplicates"]) == 1 and len(report["rejected"]) == 1


def test_markdown_preserves_multi_step_fences_and_ignores_embedded_heading():
    content = """### No. 1: Poster
**Author:** [Artist](https://example.com/artist)
**Source:** [Post](https://example.com/post)
#### Prompt
```text
First step.
### This is prompt text
```
```text
Second step with the uploaded image.
```
### No. 2: Unattributed
#### Prompt
```text
Skip this.
```
"""
    report = import_document("youmind", content, "fixture")
    assert len(report["records"]) == 1
    item = CatalogRecord.model_validate(report["records"][0])
    assert "First step" in item.prompt and "Second step" in item.prompt
    assert item.requires_reference and "CC BY 4.0" in item.license


def test_seed_prompts_covers_and_variables_are_complete():
    root = Path(__file__).resolve().parents[2]
    seeds = json.loads((root / "swiss-knife-backend/app/library/seeds.json").read_text())
    assert len(seeds) == 886 and len({item["id"] for item in seeds}) == 886
    missing = []
    for raw in seeds:
        item = CatalogRecord.model_validate(raw)
        assert item.cover_kind == "example"
        if item.cover_url:
            assert (root / "swiss-knife-frontend/public" / item.cover_url.lstrip("/")).is_file()
        else:
            missing.append(item.id)
        defaults = {field.key: field.default for field in item.fields}
        expanded = item.prompt
        for key, value in defaults.items():
            expanded = expanded.replace("{{" + key + "}}", value)
        assert len(expanded) <= 20000
    # 唯一原来源不可用案例保留完整文字，不能补一张无关假封面。
    assert len(missing) == 1


def test_parameterization_is_inert_and_snapshot_download_requires_immutable_commit():
    prompt, fields = parameterize('{argument name="thing.name" default="a & b"}')
    assert "{{thing.name}}" in prompt and fields[0]["default"] == "a & b"
    with pytest.raises(ValueError):
        fetch_snapshot("banana", "main")
    with pytest.raises(ValueError):
        fetch_snapshot("http://localhost", "a" * 40)


def test_plain_source_is_not_augmented_and_long_prompt_survives_import():
    original = "Additional direction: 这是来源原文，必须保留。" + "长原文" * 2500
    prompt, fields = parameterize(original)
    assert prompt == original and fields == []
    report = import_document(
        "banana",
        json.dumps(
            [
                {
                    "title": "Long original",
                    "prompt": original,
                    "author": "Artist",
                    "link": "https://example.com/post",
                }
            ]
        ),
        "fixture",
    )
    assert report["records"][0]["prompt"] == original
    assert report["rejected"] == []
