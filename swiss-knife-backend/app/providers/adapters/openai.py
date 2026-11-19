"""OpenAI Images 协议适配：文生图走 JSON generations，参考图走 multipart edits。"""

from pathlib import Path

from app.providers.deadlines import current_deadline
from app.providers.sdk import call_sdk
from app.providers.transport import MAX_ENCODED_IMAGE_BYTES, MAX_JSON_BYTES, _parse_images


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
):
    """将统一请求转换为 OpenAI Images 输入；默认质量与背景不显式发送。"""
    params = {"model": model, "prompt": prompt, "size": size, "n": count}
    if quality != "auto":
        params["quality"] = quality
    if background != "auto":
        params["background"] = background
    # 透明背景必须使用保留 alpha 通道的 PNG 输出。
    if background == "transparent":
        params["output_format"] = "png"
    files = [(Path(image.filename).name, image.data, image.content_type) for image in references]
    operation = "images.edit" if reference is not None else "images.generate"
    deadline = current_deadline()

    async def invoke(client, state):
        if files:
            # 官方SDK按单文件/文件列表自动构造image或image[]，无需手写multipart。
            response = await client.images.edit(
                image=files[0] if len(files) == 1 else files, **params
            )
        else:
            response = await client.images.generate(**params)
        return (
            response.model_dump(mode="json", exclude_none=True)
            if hasattr(response, "model_dump")
            else state.payload
        )

    payload = call_sdk(
        "openai",
        operation,
        base_url,
        api_key,
        {
            **params,
            "reference_images": [
                {"filename": name, "bytes": len(data), "content_type": mime}
                for name, data, mime in files
            ],
        },
        invoke,
        deadline=deadline,
        maximum=min(MAX_JSON_BYTES, MAX_ENCODED_IMAGE_BYTES * count + 64 * 1024),
    )
    return _parse_images(payload, count, deadline)
