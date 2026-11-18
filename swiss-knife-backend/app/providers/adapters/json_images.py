"""同步 JSON 生图适配：分别映射千问、Seedream 和硅基流动的字段差异。"""

import base64

from app.providers.transport import _parse_images, request_json


def generate(protocol: str, *, base_url, api_key, model, prompt, size, count, references, **_):
    """映射同步 JSON 协议差异，保留一次请求对应一次上游生成的计费边界。"""
    params = {"model": model, "prompt": prompt}
    if size != "auto":
        params["image_size" if protocol == "siliconflow" else "size"] = size
    if references:
        images = [
            f"data:{image.content_type};base64,{base64.b64encode(image.data).decode('ascii')}"
            for image in references
        ]
        params["image"] = images if len(images) > 1 else images[0]
    if protocol == "qwen_image":
        params["n"] = count
    elif protocol == "seedream":
        # 组图是一条上游请求；max_images 是上限，实际返回张数可能更少。
        params["sequential_image_generation"] = "auto" if count > 1 else "disabled"
        if count > 1:
            params["sequential_image_generation_options"] = {"max_images": count}
        params["response_format"] = "b64_json"
    # 硅基流动不发送已移除的 batch_size，也不在后台拆成多次付费请求。
    payload, deadline = request_json(base_url, "/images/generations", api_key, count, json=params)
    if protocol == "siliconflow" and isinstance(payload, dict):
        payload = {"data": payload.get("images")}
    return _parse_images(payload, count, deadline)
