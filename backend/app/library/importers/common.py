"""来源无关的纯转换规则：保留署名、生成稳定 ID，并将占位符转换为惰性文本变量。"""

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

CATEGORIES = ("人像", "角色", "电商", "海报", "风景", "图像编辑")
ARGUMENT = re.compile(
    r'\{argument\s+name=["\']([^"\']{1,100})["\']\s+default=["\']([^"\']{0,1000})["\']\s*\}'
)


@dataclass(frozen=True)
class SourcePrompt:
    """来源适配器输出的中间记录，尚未具备可发布目录的完整验证。"""

    title: str
    prompt: str
    author: str
    source_url: str
    source_id: str
    requires_reference: bool = False
    category: str = "海报"


def safe_url(value: str) -> str:
    """仅保留无嵌入凭据的 HTTPS 来源链接；无效链接以空字符串表示。"""
    try:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return ""
    except ValueError:
        return ""
    return value if len(value) <= 1000 else ""


def category_for(title: str, prompt: str = "", editing: bool = False) -> str:
    """依据标题做保守分类，明确的编辑案例优先归类为图像编辑。"""
    if editing:
        return "图像编辑"
    text = title.casefold()
    groups = (
        ("电商", r"e.?commerce|product|skincare|perfume|bottle|商品|产品|电商|食品|美食"),
        ("人像", r"portrait|selfie|avatar|profile|人像|肖像|写真|证件|头像"),
        ("角色", r"character|creature|robot|anime|角色|设定|表情|怪兽"),
        ("风景", r"landscape|cityscape|architecture|interior|scenery|建筑|风景|城市|室内"),
    )
    return next((name for name, pattern in groups if re.search(pattern, text)), "海报")


def parameterize(prompt: str) -> tuple[str, list[dict]]:
    """仅转换来源中已有的占位符，不添加正文或额外填写要求。"""
    fields = []
    used = {}

    def replace(match):
        label, default = match.groups()
        key = re.sub(r"[^\w.-]+", "_", label).strip("_")[:60] or f"parameter_{len(fields) + 1}"
        if key not in used:
            used[key] = default
            fields.append(
                {"key": key, "label": label, "type": "text", "default": default, "required": False}
            )
        return "{{" + key + "}}"

    result = ARGUMENT.sub(replace, prompt)
    for key in re.findall(r"\{\{([\w.-]{1,60})\}\}", result):
        if key not in used:
            used[key] = ""
            fields.append(
                {"key": key, "label": key, "type": "text", "default": "", "required": True}
            )
    return result, fields


def normalize(source: str, record: SourcePrompt, revision: str, status: str = "draft") -> dict:
    """保留作者、原帖、版本与许可，生成跨重复导入稳定的 ID；正文过长直接拒绝而非静默截断。"""
    prompt, fields = parameterize(record.prompt.strip())
    stable = hashlib.sha256((source + ":" + record.source_id).encode()).hexdigest()[:20]
    if not record.title.strip() or not prompt or len(prompt) > 20000 or not record.author.strip():
        raise ValueError("缺少标题、正文、作者，或提示词超过 20000 字符。")
    if record.category not in CATEGORIES:
        raise ValueError("未知素材分类。")
    source_names = {
        "banana": "Banana Prompt Quicker",
        "youmind": "YouMind OpenLab",
        "tdeh": "TDEH GPT Image 2",
    }
    licenses = {
        "banana": "MIT · 2025 glidea；保留原作者与来源",
        "youmind": "CC BY 4.0 · YouMind OpenLab；保留原作者与来源",
        "tdeh": "CC0 1.0 · 仓库标注；保留原作者与来源",
    }
    return {
        "id": f"{source}-{stable}",
        "title": record.title.strip()[:180],
        "description": "来自开放提示词库的案例，保留原作者、原帖与来源中的参数；可套用后在工作台修改。",
        "category": record.category,
        "tags": ["开放案例", "待验证", "可填参数"],
        "prompt": prompt,
        "fields": fields,
        "requires_reference": record.requires_reference,
        "cover_url": "",
        "cover_kind": "example",
        "source_name": source_names[source],
        "source_url": safe_url(record.source_url),
        "author": record.author[:200],
        "license": licenses[source],
        "source_id": record.source_id[:250],
        "source_revision": revision[:100],
        "status": status,
    }


def deduplicate(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """按规范化空白后的正文与稳定 ID 去重，并返回重复来源供审核追踪。"""
    seen_ids = set()
    seen_prompts = {}
    kept, duplicates = [], []
    for row in records:
        fingerprint = hashlib.sha256(
            re.sub(r"\s+", " ", row["prompt"]).strip().encode()
        ).hexdigest()
        existing = seen_prompts.get(fingerprint)
        if row["id"] in seen_ids or existing:
            duplicates.append(
                {
                    "id": row["id"],
                    "duplicate_of": existing or row["id"],
                    "source_url": row["source_url"],
                }
            )
            continue
        seen_ids.add(row["id"])
        seen_prompts[fingerprint] = row["id"]
        kept.append(row)
    return kept, duplicates
