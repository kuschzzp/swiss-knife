"""远程订阅传输与格式适配；有界获取标准 JSON，禁止内网访问和隐式跳转。"""

import hashlib
import json
import re
from time import monotonic

import anyio
import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.library.references import REFERENCE_REVISION, prompt_uses_reference
from app.library.schemas import CatalogRecord, validate_web_url
from app.library.source_presets import SOURCE_MIRRORS
from app.providers.deadlines import run_before_deadline
from app.providers.transport import _public_address, read_bounded_async

MAX_DOCUMENT_BYTES = 16 * 1024 * 1024
MAX_SOURCE_ITEMS = 15000
FETCH_SECONDS = 45


class RemotePrompt(BaseModel):
    """兼容公开 registry 的标准记录；新增元数据允许忽略，核心正文严格校验。"""

    model_config = ConfigDict(str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=500)
    title: str = Field(min_length=1, max_length=1000)
    prompt: str = Field(min_length=1, max_length=32000)
    description: str = Field(default="", max_length=32000)
    coverUrl: str = Field(default="", max_length=2000)
    referenceImageUrls: list[str] = Field(default_factory=list, max_length=100)
    tags: list[str] = Field(default_factory=list, max_length=100)
    author: str = Field(default="", max_length=2000)
    sourceUrl: str = Field(default="", max_length=2000)
    imageMode: str = ""

    @field_validator("id", "title", "prompt", "description", "author")
    @classmethod
    def no_control_nul(cls, value):
        """拒绝数据库不可存储的空字符，不解释提示词中的任何脚本。"""
        if "\0" in value:
            raise ValueError("订阅文本包含空字符。")
        return value


def optional_image_url(value: str) -> str:
    """不安全或缺失的可选图片不展示；不让一个旧封面阻塞整份提示词更新。"""
    try:
        return validate_web_url(value)
    except ValueError:
        return ""


def parse_document(content: bytes, source_id: str, source_name: str, homepage: str) -> list[dict]:
    """整份解析成功才交给事务替换；来源 ID 参与本地主键，多个来源不会相互覆盖。"""
    if len(content) > MAX_DOCUMENT_BYTES:
        raise ValueError("订阅文件超过 16 MB。")
    raw = json.loads(content)
    if not isinstance(raw, list) or not raw or len(raw) > MAX_SOURCE_ITEMS:
        raise ValueError("订阅必须是包含 1 到 15000 条记录的 JSON 数组。")
    records = []
    seen = set()
    revision = hashlib.sha256(content).hexdigest()
    for entry in raw:
        prompt = RemotePrompt.model_validate(entry)
        if prompt.id in seen:
            raise ValueError("订阅中存在重复的素材 ID。")
        seen.add(prompt.id)
        key = hashlib.sha256(f"{source_id}\0{prompt.id}".encode()).hexdigest()[:32]
        tags = list(dict.fromkeys(tag.strip()[:60] for tag in prompt.tags if tag.strip()))[:30]
        tags = [tag for tag in tags if "\0" not in tag]
        cover = optional_image_url(prompt.coverUrl)
        references = list(
            dict.fromkeys(
                url for value in prompt.referenceImageUrls if (url := optional_image_url(value))
            )
        )[:8]
        # 模板变量继续支持现有填写交互；普通花括号和代码片段不会被解释执行。
        variables = list(dict.fromkeys(re.findall(r"\{\{\s*([\w.-]+)\s*\}\}", prompt.prompt)))
        if len(variables) > 24 or any(len(value) > 60 for value in variables):
            raise ValueError("模板变量超过允许范围。")
        fields = [{"key": key, "label": key, "type": "text", "default": ""} for key in variables]
        record = CatalogRecord(
            id=f"{source_id}:{key}",
            title=prompt.title[:180],
            prompt=prompt.prompt,
            description=prompt.description[:2000],
            category=tags[0][:40] if tags else "其他",
            tags=tags,
            fields=fields,
            requires_reference=prompt_uses_reference(prompt.prompt)
            or prompt.imageMode.lower() == "edit",
            cover_url=cover,
            cover_kind="example",
            source_name=source_name,
            source_url=prompt.sourceUrl or homepage,
            author=prompt.author[:200],
            source_id=prompt.id[:250],
            source_revision=REFERENCE_REVISION + revision,
            status="published",
        ).model_dump()

        def image(url, role):
            return {"url": url, "thumbnail_url": url, "width": 0, "height": 0, "role": role}

        records.append(
            {
                **record,
                "subscription_id": source_id,
                "available": True,
                "images": [image(cover, "result")] if cover else [],
                "reference_images": [image(url, "reference") for url in references if url != cover]
                if record["requires_reference"]
                else [],
            }
        )
    return records


def _fetch_document_at(value: str, deadline: float) -> bytes:
    """单次受限获取，公共地址校验和读取共享传入的绝对截止时间。"""
    url = httpx.URL(value)

    async def fetch():
        address = await anyio.to_thread.run_sync(_public_address, url, abandon_on_cancel=True)
        async with httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(15, connect=8, pool=5),
            limits=httpx.Limits(max_keepalive_connections=0),
        ) as client:
            async with client.stream(
                "GET",
                url.copy_with(host=address),
                headers={"Host": url.netloc.decode("ascii"), "Accept-Encoding": "identity"},
                extensions={"sni_hostname": url.raw_host.decode("ascii")},
            ) as response:
                response.raise_for_status()
                return await read_bounded_async(response, MAX_DOCUMENT_BYTES, deadline)

    return run_before_deadline(fetch, deadline)


def fetch_document(value: str) -> bytes:
    """内置官方 Raw 不可用时回退同仓库镜像；两次请求共用 45 秒总预算。"""
    validate_web_url(value)
    started = monotonic()
    deadline = started + FETCH_SECONDS
    mirror = SOURCE_MIRRORS.get(value)
    try:
        # 为内置镜像留出足够时间；自定义源始终只访问管理员填写的原地址。
        return _fetch_document_at(value, min(deadline, started + 15) if mirror else deadline)
    except (httpx.HTTPError, OSError, ValueError, TimeoutError):
        if not mirror or monotonic() >= deadline:
            raise
        return _fetch_document_at(mirror, deadline)
