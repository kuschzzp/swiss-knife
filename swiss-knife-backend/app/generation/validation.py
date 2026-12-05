"""生成参数与单条模型能力组合的校验；供选路和后台配置复用。"""

from app.generation.contracts import JobInput
from app.providers.capabilities import (
    gemini_image_config,
    model_capabilities,
    model_reference_limit,
    validate_generation_options,
    validate_input_fidelity,
    validate_model_capabilities,
    validate_openai_size,
)
from app.providers.types import ProviderError


def model_accepts(model, submitted: JobInput) -> str | None:
    """返回该渠道不接受当前参数的原因；空字符串表示可用。"""
    caps = model_capabilities(model)
    references = submitted.all_references
    try:
        limit = model_reference_limit(model)
        if len(references) > limit:
            raise ProviderError(
                f"该模型最多支持 {limit} 张参考图。" if limit else "该模型不支持参考图。"
            )
        if submitted.mask is not None and not references:
            raise ProviderError("使用遮罩图前请先添加参考图。")
        if submitted.markup is not None and not references:
            raise ProviderError("使用标记图前请先添加参考图。")
        if submitted.mask is not None and submitted.markup is not None:
            raise ProviderError("遮罩图和标记图不能同时使用。")
        if submitted.output_format not in caps["output_formats"]:
            raise ProviderError("该模型不支持所选输出格式。")
        if submitted.output_compression is not None and not caps["output_compression"]:
            raise ProviderError("该模型不支持输出压缩率。")
        if (
            submitted.complexity is not None
            and submitted.complexity not in caps["complexity_options"]
        ):
            raise ProviderError("该模型不支持所选规划复杂度。")
        if (
            submitted.moderation != "auto"
            and submitted.moderation not in caps["moderation_options"]
        ):
            raise ProviderError("该模型不支持所选内容审核级别。")
        if submitted.input_fidelity is not None and not caps["input_fidelity"]:
            raise ProviderError("该模型不支持输入保真度。")
        validate_input_fidelity(model.upstream_model, submitted.input_fidelity)
        if submitted.mask is not None and not caps["mask"]:
            raise ProviderError("该模型不支持遮罩图。")
        if submitted.markup is not None and not caps["markup"]:
            raise ProviderError("该模型不支持标记图。")
        validate_generation_options(
            size=submitted.size,
            count=submitted.count,
            quality=submitted.quality,
            background=submitted.background,
            output_format=submitted.output_format,
            output_compression=submitted.output_compression,
            complexity=submitted.complexity,
            moderation=submitted.moderation,
            input_fidelity=submitted.input_fidelity,
        )
        validate_model_capabilities(
            model.channel.protocol,
            max_images=submitted.count,
            supports_reference=bool(references),
            quality_options=[] if submitted.quality == "auto" else [submitted.quality],
            background_options=[] if submitted.background == "auto" else [submitted.background],
            sizes=[submitted.size],
            output_formats=[submitted.output_format],
            supports_output_compression=submitted.output_compression is not None,
            complexity_options=[] if submitted.complexity is None else [submitted.complexity],
            moderation_options=[] if submitted.moderation == "auto" else [submitted.moderation],
            supports_input_fidelity=submitted.input_fidelity is not None,
            supports_mask=submitted.mask is not None,
            supports_markup=submitted.markup is not None,
            supports_custom_size=caps["custom_size"],
            max_references=len(references),
            upstream_model=model.upstream_model,
        )
        if model.channel.protocol == "openai":
            validate_openai_size(
                submitted.size,
                upstream_model=model.upstream_model,
                allow_arbitrary=caps["custom_size"],
                configured_sizes=model.sizes,
            )
        elif model.channel.protocol == "gemini":
            gemini_image_config(submitted.size)
    except ProviderError as exc:
        return exc.message
    return ""


def validate_submission(model, submitted: JobInput) -> None:
    """提交用例使用的断言版本；不通过时抛出与 HTTP 400 对应的业务拒绝。"""
    from app.generation.contracts import JobRejected

    error = model_accepts(model, submitted)
    if error:
        raise JobRejected(error)
