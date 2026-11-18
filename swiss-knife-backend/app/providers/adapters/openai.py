"""OpenAI Images 协议适配：文生图走 JSON generations，参考图走 multipart edits。"""

from pathlib import Path

from app.providers.transport import _parse_images, request_json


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
    if reference is None:
        endpoint = "/images/generations"
        body = {"json": params}
    else:
        # 编辑接口使用 multipart，不能将文件字节放入 generations 的 JSON。
        endpoint = "/images/edits"
        body = {
            "data": params,
            "files": [
                (
                    "image[]" if len(references) > 1 else reference_field,
                    (Path(image.filename).name, image.data, image.content_type),
                )
                for image in references
            ],
        }

    payload, deadline = request_json(base_url, endpoint, api_key, count, **body)
    return _parse_images(payload, count, deadline)
