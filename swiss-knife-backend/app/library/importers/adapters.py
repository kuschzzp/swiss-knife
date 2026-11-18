"""开放仓库格式适配：只读取 JSON 或 Markdown 中的提示词，不抓取媒体、不执行文本。"""

import json
import re

from app.library.importers.common import SourcePrompt, category_for, safe_url


class SourceFormatError(ValueError):
    """公开来源文档格式与适配器预期不一致。"""

    pass


def banana_prompts(content: str) -> list[SourcePrompt]:
    """解析 Banana 公开 JSON；缺少作者或有效原帖的记录跳过，不将官网名当作完整归属。"""
    payload = json.loads(content)
    records = payload.get("prompts") if isinstance(payload, dict) else payload
    if not isinstance(records, list) or len(records) > 10000:
        raise SourceFormatError("Banana 文件必须是最多 10000 条的 JSON 数组。")
    result = []
    for row in records:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("prompt"), str)
            or not isinstance(row.get("title"), str)
        ):
            continue
        author = row.get("author")
        link = safe_url(row.get("link", "")) if isinstance(row.get("link", ""), str) else ""
        if not isinstance(author, str) or not author.strip() or not link:
            # 只有官网名而没有原作者和原帖，不构成可追踪的素材归属。
            continue
        edit = row.get("mode") == "edit"
        result.append(
            SourcePrompt(
                row["title"],
                row["prompt"],
                author,
                link,
                link + ":" + row["title"],
                edit,
                category_for(row["title"], editing=edit),
            )
        )
    return result


def _sections(content: str):
    # 提示词正文的代码围栏也可能包含标题，只在围栏外开始新案例。
    """仅在代码围栏外识别 Markdown 案例标题，避免提示词自身的标题切碎一个案例。"""
    current, buffer = "", []
    fenced = False
    for line in content.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("### "):
            if current:
                yield current, "\n".join(buffer)
            current, buffer = line[4:].strip(), []
        else:
            buffer.append(line)
    if current:
        yield current, "\n".join(buffer)


def markdown_prompts(content: str, source: str) -> list[SourcePrompt]:
    """读取带明确 Prompt 标签、作者与原帖的案例；多个围栏按顺序合并保留多步骤提示词。"""
    result = []
    for heading, section in _sections(content):
        # 只读取明确标记为提示词的代码块，排除安装或 API 调用示例。
        if not re.search(r"(?:####[^\n]*Prompt|\*\*(?:提示词|Prompt)[^\n]*\*\*)", section, re.I):
            continue
        blocks = re.findall(r"```[^\n]*\n([\s\S]*?)\n```", section)
        if not blocks:
            continue
        if source == "youmind":
            author = re.search(r"\*\*Author:\*\*\s*\[([^\]]+)\]", section)
            origin = re.search(r"\*\*Source:\*\*\s*\[[^\]]*\]\((https://[^\s)]+)\)", section)
            title = re.sub(r"^No\.\s*\d+:\s*", "", heading)
        else:
            author = re.search(r"\(by\s*\[([^\]]+)\]", heading)
            origin = re.search(r"\[([^\]]+)\]\((https://[^\s)]+)\)", heading)
            title = origin.group(1) if origin else re.sub(r"^Case\s+\d+:\s*", "", heading)
            if not author or not origin:
                source_line = re.search(
                    r"\*\*Source\*\*:\s*\[([^\]]+)\]\((https://[^\s)]+)\)", section
                )
                if source_line:
                    author = source_line
                    origin = source_line
        if not author or not origin:
            continue
        url = safe_url(origin.group(1) if source == "youmind" else origin.group(2))
        if not url:
            continue
        # 多步骤正文整体保留，不因取第一个代码块而静默丢失后续步骤。
        prompt = "\n\n".join(block.strip() for block in blocks if block.strip())
        needs_reference = bool(
            re.search(
                r"(?:provided|uploaded|input|reference|attached)\s+(?:image|photo)|图一|参考图|上传.*照片|附图",
                prompt,
                re.I,
            )
        )
        category = category_for(title)
        result.append(
            SourcePrompt(
                title, prompt, author.group(1), url, url + ":" + title, needs_reference, category
            )
        )
    return result


ADAPTERS = {
    "banana": banana_prompts,
    "youmind": lambda content: markdown_prompts(content, "youmind"),
    "tdeh": lambda content: markdown_prompts(content, "tdeh"),
}
