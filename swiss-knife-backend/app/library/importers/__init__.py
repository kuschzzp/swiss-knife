"""开放来源导入流水线：解析、归一化、完整验证与去重；默认仅生成待审核记录。"""

from app.library.importers.adapters import ADAPTERS, SourceFormatError
from app.library.importers.common import deduplicate, normalize
from app.library.importers.fetch import fetch_snapshot
from app.library.schemas import CatalogRecord


def import_document(source: str, content: str, revision: str, *, publish: bool = False) -> dict:
    """按来源适配、校验和去重生成报告；单条错误可供审核，默认状态始终为草稿。"""
    if source not in ADAPTERS:
        raise ValueError("未知素材来源。")
    parsed = ADAPTERS[source](content)
    records, rejected = [], []
    for row in parsed:
        try:
            records.append(
                CatalogRecord.model_validate(
                    normalize(source, row, revision, "published" if publish else "draft")
                ).model_dump()
            )
        except ValueError as exc:
            rejected.append({"title": row.title[:180], "reason": str(exc)})
    records, duplicates = deduplicate(records)
    return {
        "records": records,
        "parsed": len(parsed),
        "rejected": rejected,
        "duplicates": duplicates,
    }


__all__ = ["import_document", "fetch_snapshot", "SourceFormatError"]
