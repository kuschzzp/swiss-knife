"""来源快照传输：只下载受支持仓库的固定 commit，限制体积且拒绝重定向。"""

import re

import httpx

REPOSITORIES = {
    "banana": ("glidea/banana-prompt-quicker", "prompts.json"),
    "youmind": ("YouMind-OpenLab/awesome-gpt-image-2", "README.md"),
    "tdeh": ("tigerowo/awesome-gpt-image-2-prompts", "README.md"),
}
MAX_DOCUMENT_BYTES = 8 * 1024 * 1024


def fetch_snapshot(source: str, revision: str) -> str:
    """只允许已登记仓库和完整 commit 的原始文档；禁重定向、限时限体积，不抓取网页或预览图片。"""
    if source not in REPOSITORIES or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("请选择受支持来源并提供完整的 40 位 Git commit。")
    repo, filename = REPOSITORIES[source]
    url = f"https://raw.githubusercontent.com/{repo}/{revision}/{filename}"
    with httpx.Client(
        timeout=httpx.Timeout(20, connect=5), trust_env=False, follow_redirects=False
    ) as client:
        with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("来源文档返回了不支持的压缩编码。")
            content = bytearray()
            for chunk in response.iter_bytes():
                if len(content) + len(chunk) > MAX_DOCUMENT_BYTES:
                    raise ValueError("来源文档超过 8 MB。")
                content.extend(chunk)
    return content.decode("utf-8-sig")
