"""Synchronous vendors using JSON reference images, with distinct wire contracts."""
import base64

from ..transport import _parse_images, request_json



def generate(protocol: str, *, base_url, api_key, model, prompt, size, count, reference, **_):
    params = {"model": model, "prompt": prompt}
    if size != "auto":
        params["image_size" if protocol == "siliconflow" else "size"] = size
    if reference:
        params["image"] = f"data:{reference.content_type};base64,{base64.b64encode(reference.data).decode('ascii')}"
    if protocol == "qwen_image":
        params["n"] = count
    elif protocol == "seedream":
        # A group is one upstream request; generated count may be below max_images.
        params["sequential_image_generation"] = "auto" if count > 1 else "disabled"
        if count > 1:
            params["sequential_image_generation_options"] = {"max_images": count}
        params["response_format"] = "b64_json"
    # SiliconFlow removed batch_size: never multiply requests behind the user's back.
    payload, deadline = request_json(base_url, "/images/generations", api_key, count, json=params)
    if protocol == "siliconflow" and isinstance(payload, dict):
        payload = {"data": payload.get("images")}
    return _parse_images(payload, count, deadline)
