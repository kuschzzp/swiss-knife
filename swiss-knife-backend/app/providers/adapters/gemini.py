"""Gemini 原生 generateContent 适配；单次请求最多保留一张有效结果。"""

from google.genai import types

from app.providers.capabilities import gemini_image_config
from app.providers.deadlines import current_deadline
from app.providers.errors import describe_upstream_error
from app.providers.sdk import call_sdk
from app.providers.transport import _parse_images
from app.providers.types import GenerationResult, ProviderUncertain


def generate(*, base_url, api_key, model, prompt, size, references, **_):
    """构造原生多模态内容，并将首个候选中的非思考图片转换为统一结果。"""
    parts = [types.Part.from_text(text=prompt)]
    for reference in references:
        parts.append(types.Part.from_bytes(data=reference.data, mime_type=reference.content_type))
    config = {
        "response_modalities": ["TEXT", "IMAGE"],
        "automatic_function_calling": {"disable": True},
    }
    image_config = gemini_image_config(size)
    if image_config:
        config["image_config"] = image_config
    deadline = current_deadline()

    async def invoke(client, state):
        response = await client.models.generate_content(
            model=model.removeprefix("models/"),
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(**config),
        )
        # Gemini类型转换可能省略网关扩展和finishMessage；保留已受限读取的原始正文。
        return (
            state.payload
            if isinstance(state.payload, dict)
            else response.model_dump(mode="json", by_alias=True, exclude_none=True)
        )

    payload = call_sdk(
        "gemini",
        "models.generate_content",
        base_url,
        api_key,
        {
            "model": model,
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        part.model_dump(mode="json", by_alias=True, exclude_none=True)
                        for part in parts
                    ],
                }
            ],
            "config": config,
        },
        invoke,
        deadline=deadline,
    )
    entries = []
    refusal_text = []
    finish_reason = ""
    finish_message = ""
    # 不把思考过程图片作为用户结果，也不将多个候选拼成虚构批次。
    candidates = payload.get("candidates", []) if isinstance(payload, dict) else []
    if isinstance(candidates, list):
        for candidate in candidates[:1]:
            if isinstance(candidate, dict):
                finish_reason = candidate.get("finishReason", "")
                finish_message = candidate.get("finishMessage", "")
            content = candidate.get("content", {}) if isinstance(candidate, dict) else {}
            output_parts = content.get("parts", []) if isinstance(content, dict) else []
            if not isinstance(output_parts, list):
                continue
            for part in output_parts:
                if not isinstance(part, dict) or part.get("thought"):
                    continue
                if isinstance(part.get("text"), str):
                    refusal_text.append(part["text"])
                inline = part.get("inlineData", part.get("inline_data", {}))
                if isinstance(inline, dict) and str(
                    inline.get("mimeType", inline.get("mime_type", ""))
                ).startswith("image/"):
                    entries.append({"b64_json": inline.get("data")})
    if not entries:
        feedback = payload.get("promptFeedback", {}) if isinstance(payload, dict) else {}
        feedback = feedback if isinstance(feedback, dict) else {}
        reason = feedback.get("blockReason") or finish_reason
        message = feedback.get("blockReasonMessage") or finish_message or " ".join(refusal_text)
        if reason or message:
            raise ProviderUncertain(
                describe_upstream_error(
                    {"code": reason, "message": message},
                    api_key=api_key,
                    fallback="Gemini未返回图片，请检查提示词和模型能力。",
                )
            )
    return GenerationResult(
        _parse_images({"data": entries}, 1, deadline),
        usage=payload.get("usageMetadata", payload.get("usage_metadata", {}))
        if isinstance(payload, dict)
        else {},
    )
