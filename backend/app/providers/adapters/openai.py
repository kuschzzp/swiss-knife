"""OpenAI Images generations / multipart edits adapter."""
from pathlib import Path
from ..transport import _parse_images, request_json


def generate(*, base_url, api_key, model, prompt, size, count, reference, reference_field, quality, background):
    params = {"model": model, "prompt": prompt, "size": size, "n": count}
    if quality != "auto":
        params["quality"] = quality
    if background != "auto":
        params["background"] = background
    if background == "transparent":
        params["output_format"] = "png"
    if reference is None:
        endpoint = "/images/generations"
        body = {"json": params}
    else:
        endpoint = "/images/edits"
        body = {
            "data": params,
            "files": {
                reference_field: (Path(reference.filename).name, reference.data, reference.content_type),
            },
        }

    payload, deadline = request_json(base_url, endpoint, api_key, count, **body)
    return _parse_images(payload, count, deadline)
