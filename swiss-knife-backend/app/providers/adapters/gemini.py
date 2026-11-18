"""Gemini 原生 generateContent 适配；单次请求最多保留一张有效结果。"""

import base64
from urllib.parse import quote

from app.providers.capabilities import gemini_image_config
from app.providers.transport import _parse_images, request_json


def generate(*, base_url, api_key, model, prompt, size, references, **_):
    """构造原生多模态内容，并将首个候选中的非思考图片转换为统一结果。"""
    parts = [{"text": prompt}]
    for reference in references:
        parts.append(
            {
                "inlineData": {
                    "mimeType": reference.content_type,
                    "data": base64.b64encode(reference.data).decode("ascii"),
                }
            }
        )
    config = {"responseModalities": ["TEXT", "IMAGE"]}
    image_config = gemini_image_config(size)
    if image_config:
        config["imageConfig"] = image_config
    endpoint = f"/models/{quote(model.removeprefix('models/'), safe='')}:generateContent"
    payload, deadline = request_json(
        base_url,
        endpoint,
        api_key,
        1,
        headers={"x-goog-api-key": api_key},
        json={"contents": [{"role": "user", "parts": parts}], "generationConfig": config},
    )
    entries = []
    # 不把思考过程图片作为用户结果，也不将多个候选拼成虚构批次。
    candidates = payload.get("candidates", []) if isinstance(payload, dict) else []
    if isinstance(candidates, list):
        for candidate in candidates[:1]:
            content = candidate.get("content", {}) if isinstance(candidate, dict) else {}
            output_parts = content.get("parts", []) if isinstance(content, dict) else []
            if not isinstance(output_parts, list):
                continue
            for part in output_parts:
                if not isinstance(part, dict) or part.get("thought"):
                    continue
                inline = part.get("inlineData", part.get("inline_data", {}))
                if isinstance(inline, dict) and str(
                    inline.get("mimeType", inline.get("mime_type", ""))
                ).startswith("image/"):
                    entries.append({"b64_json": inline.get("data")})
    return _parse_images({"data": entries}, 1, deadline)
