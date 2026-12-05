"""OpenAI Images 协议适配：文生图走 JSON generations，参考图走 multipart edits。"""

from pathlib import Path

from app.providers.deadlines import current_deadline
from app.providers.sdk import call_sdk
from app.providers.transport import MAX_ENCODED_IMAGE_BYTES, MAX_JSON_BYTES, _parse_images
from app.providers.types import GenerationResult, ProviderError


def _metadata(payload: object) -> tuple[dict, dict]:
    """从上游响应提取 token 用量和实际生效参数；缺失时返回空字典。"""
    if not isinstance(payload, dict):
        return {}, {}
    usage = payload.get("usage")
    actual = {
        key: payload[key]
        for key in ("output_format", "quality", "size", "background", "safety_identifier")
        if payload.get(key) is not None
    }
    return (usage if isinstance(usage, dict) else {}), actual


def generate(
    *,
    base_url,
    api_key,
    model,
    prompt,
    size,
    count,
    reference,
    references,
    reference_field,
    quality,
    background,
    output_format="png",
    output_compression=None,
    complexity=None,
    moderation="auto",
    input_fidelity=None,
    mask=None,
    markup=None,
    safety_identifier=None,
):
    """将统一请求转换为 OpenAI Images 输入；默认质量与背景不显式发送。"""
    params = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "output_format": output_format,
    }
    if quality != "auto":
        params["quality"] = quality
    if background != "auto":
        params["background"] = background
    if output_compression is not None:
        params["output_compression"] = output_compression
    if complexity is not None:
        params["complexity"] = complexity
    if moderation != "auto":
        params["moderation"] = moderation
    if input_fidelity is not None:
        params["input_fidelity"] = input_fidelity
    if safety_identifier:
        params["safety_identifier"] = safety_identifier
    files = [(Path(image.filename).name, image.data, image.content_type) for image in references]
    operation = "images.edit" if reference is not None else "images.generate"
    deadline = current_deadline()
    reference_info = [
        {"filename": name, "bytes": len(data), "content_type": mime} for name, data, mime in files
    ]
    extra_files = {}
    if mask is not None:
        extra_files["mask"] = (Path(mask.filename).name, mask.data, mask.content_type)
    if markup is not None:
        extra_files["markup"] = (Path(markup.filename).name, markup.data, markup.content_type)

    def request_images(n: int):
        request_params = {**params, "n": n}

        async def invoke(client, state):
            if files:
                # 官方SDK按单文件/文件列表自动构造image或image[]，无需手写multipart。
                response = await client.images.edit(
                    image=files[0] if len(files) == 1 else files,
                    **extra_files,
                    **request_params,
                )
            else:
                response = await client.images.generate(**request_params)
            return (
                response.model_dump(mode="json", exclude_none=True)
                if hasattr(response, "model_dump")
                else state.payload
            )

        return call_sdk(
            "openai",
            operation,
            base_url,
            api_key,
            {
                **request_params,
                "reference_images": reference_info,
                "has_mask": mask is not None,
                "has_markup": markup is not None,
            },
            invoke,
            deadline=deadline,
            maximum=min(MAX_JSON_BYTES, MAX_ENCODED_IMAGE_BYTES * n + 64 * 1024),
        )

    payload = request_images(count)
    images = _parse_images(payload, count, deadline)
    # 兼容忽略 n 的网关。按响应中缺少的条目补图，避免重新请求已返回但无法读取的图片。
    for _ in range(count - len(payload["data"])):
        try:
            images.extend(_parse_images(request_images(1), 1, deadline))
        except ProviderError:
            break
    usage, actual = _metadata(payload)
    return GenerationResult(images, usage=usage, actual=actual)
