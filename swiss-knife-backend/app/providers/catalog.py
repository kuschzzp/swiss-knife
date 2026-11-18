"""按协议发现模型目录；发现不会启用模型，也不代表生图权限已验证。"""

import json
import re
from time import monotonic

import httpx

from app.providers.presets import hints_for_protocol
from app.providers.transport import read_bounded

MAX_CATALOG_BYTES = 4 * 1024 * 1024
MAX_CATALOG_MODELS = 2000


class CatalogError(Exception):
    """模型目录读取失败；错误内容不会透传上游认证响应或密钥。"""

    pass


def discover_catalog(base_url: str, api_key: str, protocol: str = "openai") -> dict:
    """按协议读取远程或内置目录；远程分页共享总字节、数量与时间限制，避免无限分页和过大响应。"""
    if protocol in {"qwen_image", "seedream"}:
        return {
            "models": [
                {"upstream_model": name, "image_candidate": True}
                for name in hints_for_protocol(protocol)
            ],
            "source": "builtin",
            "notice": "内置参考列表：没有向上游验证密钥或模型权限，请在厂商控制台核对并按需手动添加。",
        }
    if protocol not in {"openai", "siliconflow", "gemini"}:
        raise CatalogError("当前协议不支持模型目录。")
    headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
    headers.update(
        {"x-goog-api-key": api_key}
        if protocol == "gemini"
        else {"Authorization": f"Bearer {api_key}"}
    )
    records = []
    token = None
    tokens = set()
    deadline = monotonic() + 20
    remaining = MAX_CATALOG_BYTES
    try:
        with httpx.Client(
            timeout=httpx.Timeout(15, connect=5), trust_env=False, follow_redirects=False
        ) as client:
            for _ in range(10):
                with client.stream(
                    "GET",
                    base_url.rstrip("/") + "/models",
                    headers=headers,
                    params={"pageSize": 200, **({"pageToken": token} if token else {})}
                    if protocol == "gemini"
                    else None,
                ) as response:
                    if response.status_code in {401, 403}:
                        raise CatalogError("渠道鉴权失败，请检查 API Key。")
                    if not response.is_success:
                        raise CatalogError(f"渠道未能返回模型目录（HTTP {response.status_code}）。")
                    data = read_bounded(response, remaining, deadline)
                    remaining -= len(data)
                    payload = json.loads(data)
                batch = (
                    payload.get("models" if protocol == "gemini" else "data")
                    if isinstance(payload, dict)
                    else None
                )
                if not isinstance(batch, list) or len(records) + len(batch) > MAX_CATALOG_MODELS:
                    raise CatalogError("渠道返回了无效或过大的模型目录。")
                records.extend(batch)
                token = payload.get("nextPageToken") if protocol == "gemini" else None
                if not token:
                    break
                if not isinstance(token, str) or len(token) > 2048 or token in tokens:
                    raise CatalogError("模型目录分页无效。")
                tokens.add(token)
            else:
                raise CatalogError("模型目录分页过多，请手动配置模型。")
    except (httpx.HTTPError, ValueError, RecursionError) as exc:
        raise CatalogError("无法读取渠道模型目录，请检查地址和网络。") from exc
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
        "notice": "来自上游模型目录；是否支持生图和各项参数仍需按模型文档确认。",
    }


def discover_models(base_url: str, api_key: str, protocol: str = "openai") -> list[dict]:
    """保留非 UI 调用方的列表返回接口；目录来源与提示仍由 discover_catalog 定义。"""
    return discover_catalog(base_url, api_key, protocol)["models"]
