"""按协议发现模型目录；发现不会启用模型，也不代表生图权限已验证。"""

import logging
import re
from time import monotonic

from app.core.logging import log_context, log_event
from app.providers.sdk import call_sdk
from app.providers.types import ProviderError

LOGGER = logging.getLogger(__name__)

MAX_CATALOG_BYTES = 4 * 1024 * 1024
MAX_CATALOG_MODELS = 2000


class CatalogError(Exception):
    """模型目录读取失败；错误内容不会透传上游认证响应或密钥。"""

    pass


def _discover_catalog(base_url: str, api_key: str, protocol: str = "openai") -> dict:
    """按协议读取远程目录；所有分页共享字节、数量与时间限制。"""
    if protocol not in {"openai", "gemini"}:
        raise CatalogError("当前协议不支持模型目录。")
    records = []
    tokens = set()
    deadline = monotonic() + 20

    async def load(client, state):
        # 两类模型目录都使用官方资源接口；Google的Pager负责后续pageToken序列化。
        pager = (
            await client.models.list(config={"page_size": 200})
            if protocol == "gemini"
            else await client.models.list()
        )
        for page_index in range(10):
            payload = state.payload
            batch = (
                payload.get("models" if protocol == "gemini" else "data")
                if isinstance(payload, dict)
                else None
            )
            if not isinstance(batch, list) or len(records) + len(batch) > MAX_CATALOG_MODELS:
                raise ProviderError("渠道返回了无效或过大的模型目录。")
            records.extend(batch)
            token = payload.get("nextPageToken") if protocol == "gemini" else None
            if not token:
                return
            if not isinstance(token, str) or len(token) > 2048 or token in tokens:
                raise ProviderError("模型目录分页无效。")
            tokens.add(token)
            if page_index == 9:
                raise ProviderError("模型目录分页过多，请手动配置模型。")
            await pager.next_page()
        raise ProviderError("模型目录分页过多，请手动配置模型。")

    try:
        call_sdk(
            protocol,
            "models.list",
            base_url,
            api_key,
            {},
            load,
            deadline=deadline,
            maximum=MAX_CATALOG_BYTES,
            catalog=True,
        )
    except ProviderError as exc:
        raise CatalogError(exc.message) from None
    models = {}
    for record in records:
        model_id = (
            record.get("name" if protocol == "gemini" else "id")
            if isinstance(record, dict)
            else None
        )
        if not isinstance(model_id, str):
            continue
        model_id = (
            model_id.removeprefix("models/").strip() if protocol == "gemini" else model_id.strip()
        )
        if (
            not model_id
            or len(model_id) > 150
            or any(ord(char) < 33 or ord(char) == 127 for char in model_id)
        ):
            continue
        modalities = record.get("output_modalities", [])
        image_candidate = (isinstance(modalities, list) and "image" in modalities) or bool(
            re.search(
                r"image|dall[ -]?e|flux|stable.diffusion|imagen|nano.banana|kolors", model_id, re.I
            )
        )
        models[model_id] = {"upstream_model": model_id, "image_candidate": image_candidate}
    return {
        "models": list(models.values()),
        "source": "remote",
        "notice": "已读取目录，生图权限需另行确认。",
    }


def discover_catalog(base_url: str, api_key: str, protocol: str = "openai") -> dict:
    """为模型发现记录来源、数量和总耗时，不打印渠道地址、认证头或分页令牌。"""
    started = monotonic()
    with log_context(protocol=protocol):
        log_event(LOGGER, logging.INFO, "provider.catalog_started", "开始读取渠道模型目录")
        try:
            catalog = _discover_catalog(base_url, api_key, protocol)
        except Exception:
            log_event(
                LOGGER,
                logging.WARNING,
                "provider.catalog_failed",
                "渠道模型目录读取失败",
                exc_info=True,
                reason="catalog_read_failed",
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        log_event(
            LOGGER,
            logging.INFO,
            "provider.catalog_completed",
            "渠道模型目录读取完成",
            source=catalog["source"],
            model_count=len(catalog["models"]),
            duration_ms=round((monotonic() - started) * 1000, 2),
        )
        return catalog


def discover_models(base_url: str, api_key: str, protocol: str = "openai") -> list[dict]:
    """保留非 UI 调用方的列表返回接口；目录来源与提示仍由 discover_catalog 定义。"""
    return discover_catalog(base_url, api_key, protocol)["models"]
