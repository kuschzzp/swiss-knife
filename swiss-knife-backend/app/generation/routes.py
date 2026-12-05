"""前台 HTTP 入口：模型目录、旧模板、生成任务与私有结果图片。

这里负责请求解析、权限依赖和响应表示；选路、幂等与额度事务交给 generation
应用模块。列表与详情统一使用七日可见范围，图片请求还会再次检查归属。"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth.sessions import require_csrf, require_user
from app.generation.constants import BEIJING
from app.generation.contracts import JobInput
from app.generation.deletion import delete_job
from app.generation.queries import available_models, visible_jobs
from app.generation.retry import retry_job
from app.generation.submission import submit_job
from app.library.catalog import visible_conditions
from app.library.models import CatalogItem
from app.library.templates import TEMPLATE_PREFIX
from app.media.files import (
    MAX_REFERENCE_BYTES,
    MAX_REFERENCES,
    asset_path,
    read_markup,
    read_mask,
    read_reference,
    reference_metadata,
)
from app.persistence.database import get_db, utc_now
from app.persistence.models import GeneratedAsset, ImageModel, Job, PromptTemplate, User
from app.persistence.queries import literal_contains_pattern
from app.providers.capabilities import model_capabilities, model_reference_limit

router = APIRouter(prefix="/api")
PAGE_SIZE = 24


def serialize_job(job: Job) -> dict:
    """构造前台任务摘要与受控图片地址；响应不包含渠道密钥或服务器媒体路径。"""
    images = []
    for image in job.images:
        url = f"/api/images/{image.id}/"
        images.append({"id": str(image.id), "url": url, "download_url": f"{url}?download=1"})
    return {
        "id": str(job.id),
        "prompt": job.prompt,
        "model_name": job.model_name,
        "upstream_model": job.upstream_model,
        "size": job.size,
        "count": job.count,
        "quality": job.quality,
        "background": job.background,
        "output_format": job.output_format,
        "output_compression": job.output_compression,
        "complexity": job.complexity,
        "moderation": job.moderation,
        "input_fidelity": job.input_fidelity,
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_seconds": (
            round((job.finished_at - job.started_at).total_seconds(), 2)
            if job.finished_at and job.started_at
            else None
        ),
        "has_reference": bool(reference_metadata(job)),
        "reference_count": len(reference_metadata(job)),
        "has_mask": bool(job.mask_extension),
        "has_markup": bool(job.markup_extension),
        "usage": job.usage or {},
        "actual": job.actual or {},
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "error": job.error,
        "images": images,
    }


def _variant_payload(model) -> dict:
    """把模型记录整理成前台可独立校验的能力组合。"""
    capabilities = model_capabilities(model)
    return {
        "sizes": model.sizes,
        "max_images": model.max_images,
        "supports_reference": model.supports_reference,
        "max_references": model_reference_limit(model),
        "quality_options": model.quality_options,
        "background_options": model.background_options,
        "output_formats": capabilities["output_formats"],
        "supports_output_compression": capabilities["output_compression"],
        "complexity_options": capabilities["complexity_options"],
        "moderation_options": capabilities["moderation_options"],
        "supports_input_fidelity": capabilities["input_fidelity"],
        "supports_mask": capabilities["mask"],
        "supports_markup": capabilities["markup"],
        "supports_custom_size": capabilities["custom_size"],
    }


@router.get("/models/", dependencies=[Depends(require_user)])
def list_models(db: Session = Depends(get_db)):
    """把同一上游模型的可用渠道合并展示，同时保留 variants 表示各渠道真实能力组合。"""
    groups: dict[str, list[ImageModel]] = {}
    for model in db.scalars(available_models().order_by(ImageModel.id)):
        groups.setdefault(model.upstream_model, []).append(model)
    ordered = sorted(
        groups.values(),
        key=lambda group: (
            not any(model.is_default for model in group),
            group[0].name.casefold(),
            group[0].id,
        ),
    )
    return [
        {
            "id": group[0].id,
            "name": group[0].name,
            "upstream_model": group[0].upstream_model,
            "supports_reference": any(model.supports_reference for model in group),
            "max_references": max(model_reference_limit(model) for model in group),
            "sizes": list(dict.fromkeys(size for model in group for size in model.sizes)),
            "max_images": max(model.max_images for model in group),
            "quality_options": list(
                dict.fromkeys(value for model in group for value in model.quality_options)
            ),
            "background_options": list(
                dict.fromkeys(value for model in group for value in model.background_options)
            ),
            "output_formats": list(
                dict.fromkeys(
                    value
                    for model in group
                    for value in model_capabilities(model)["output_formats"]
                )
            ),
            "supports_output_compression": any(
                model_capabilities(model)["output_compression"] for model in group
            ),
            "complexity_options": list(
                dict.fromkeys(
                    value
                    for model in group
                    for value in model_capabilities(model)["complexity_options"]
                )
            ),
            "moderation_options": list(
                dict.fromkeys(
                    value
                    for model in group
                    for value in model_capabilities(model)["moderation_options"]
                )
            ),
            "supports_input_fidelity": any(
                model_capabilities(model)["input_fidelity"] for model in group
            ),
            "supports_mask": any(model_capabilities(model)["mask"] for model in group),
            "supports_markup": any(model_capabilities(model)["markup"] for model in group),
            "supports_custom_size": any(
                model_capabilities(model)["custom_size"] for model in group
            ),
            "variants": [_variant_payload(model) for model in group],
        }
        for group in ordered
    ]


@router.get("/templates/", dependencies=[Depends(require_user)])
def list_templates(db: Session = Depends(get_db)):
    """返回启用的旧模板；这里只暴露示例图 API 地址，不暴露私有文件名路径。"""
    visible_ids = {
        int(identifier.removeprefix(TEMPLATE_PREFIX))
        for identifier in db.scalars(
            select(CatalogItem.id).where(
                *visible_conditions(), CatalogItem.id.startswith(TEMPLATE_PREFIX)
            )
        )
        if identifier.removeprefix(TEMPLATE_PREFIX).isdigit()
    }
    templates = db.scalars(
        select(PromptTemplate)
        .where(PromptTemplate.enabled.is_(True), PromptTemplate.id.in_(visible_ids))
        .order_by(PromptTemplate.order, PromptTemplate.id)
    )
    return [
        {
            "id": template.id,
            "name": template.name,
            "category": template.category,
            "prompt": template.prompt,
            "requires_reference": template.requires_reference,
            "example_image_url": f"/api/templates/{template.id}/example/"
            if template.example_image
            else None,
        }
        for template in templates
    ]


@router.get("/jobs/")
def list_jobs(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    status: Literal["queued", "running", "succeeded", "failed", "uncertain"] | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    created_from: date | None = None,
    created_to: date | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """查询当前用户七日内记录，支持状态/关键词/北京时间日期筛选与稳定分页。"""
    if created_from and created_to and created_from > created_to:
        raise HTTPException(422, "开始日期不能晚于结束日期。")
    query = visible_jobs(user)
    if status == "failed":
        query = query.where(Job.status.in_(["failed", "uncertain"]))
    elif status:
        query = query.where(Job.status == status)
    if q.strip():
        term = q.strip()
        pattern = literal_contains_pattern(term)
        matches = [
            Job.prompt.ilike(pattern, escape="\\"),
            Job.model_name.ilike(pattern, escape="\\"),
        ]
        try:
            matches.append(Job.id == UUID(term))
        except ValueError:
            pass
        query = query.where(or_(*matches))
    beijing = BEIJING
    if created_from:
        if created_from == date.min:
            raise HTTPException(422, "开始日期超出支持范围。")
        query = query.where(
            Job.created_at >= datetime.combine(created_from, time.min, beijing).astimezone(UTC)
        )
    if created_to:
        if created_to == date.max:
            raise HTTPException(422, "结束日期超出支持范围。")
        end = created_to + timedelta(days=1)
        query = query.where(
            Job.created_at < datetime.combine(end, time.min, beijing).astimezone(UTC)
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    records = list(
        db.scalars(
            query.options(selectinload(Job.images))
            .order_by(Job.created_at.desc(), Job.id.desc())
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE + 1)
        )
    )
    return {
        "items": [serialize_job(job) for job in records[:PAGE_SIZE]],
        "next_page": page + 1 if len(records) > PAGE_SIZE else None,
        "total": total or 0,
        "page": page,
        "page_size": PAGE_SIZE,
    }


@router.post("/jobs/", status_code=202, dependencies=[Depends(require_csrf)])
def create_job(
    request: Request,
    response: Response,
    prompt: Annotated[str, Form(max_length=32000)],
    model: Annotated[int, Form(ge=1, le=2**31 - 1)],
    size: Annotated[str, Form(max_length=24)],
    request_id: Annotated[UUID, Form()],
    count: Annotated[int, Form(ge=1, le=10)] = 1,
    quality: Annotated[Literal["auto", "low", "medium", "high", "xhigh", "max"], Form()] = "auto",
    background: Annotated[Literal["auto", "opaque", "transparent"], Form()] = "auto",
    output_format: Annotated[Literal["png", "webp", "jpeg"], Form()] = "png",
    output_compression: Annotated[int | None, Form(ge=0, le=100)] = None,
    complexity: Annotated[Literal["low", "medium", "high"] | None, Form()] = None,
    moderation: Annotated[Literal["auto", "low"], Form()] = "auto",
    input_fidelity: Annotated[Literal["high", "low"] | None, Form()] = None,
    reference: Annotated[UploadFile | None, File()] = None,
    references: Annotated[list[UploadFile] | None, File()] = None,
    mask: Annotated[UploadFile | None, File()] = None,
    markup: Annotated[UploadFile | None, File()] = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """解析表单与参考图后调用提交用例；同一幂等请求重复提交返回原任务和 200。"""
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(400, "请输入提示词。")
    try:
        uploads = ([reference] if reference is not None else []) + (references or [])
        if len(uploads) > MAX_REFERENCES:
            raise ValueError(f"最多添加 {MAX_REFERENCES} 张参考图。")
        uploaded = []
        total_bytes = 0
        for image in uploads:
            parsed = read_reference(image)
            total_bytes += len(parsed.data)
            if total_bytes > MAX_REFERENCE_BYTES:
                raise ValueError("参考图总大小不能超过 100 MB。")
            uploaded.append(parsed)
        if mask is not None and not uploaded:
            raise ValueError("使用遮罩图前请先添加参考图。")
        if markup is not None and not uploaded:
            raise ValueError("使用标记图前请先添加参考图。")
        if mask is not None and markup is not None:
            raise ValueError("遮罩图和标记图不能同时使用。")
        parsed_mask = read_mask(mask, uploaded[0]) if mask is not None else None
        parsed_markup = read_markup(markup, uploaded[0]) if markup is not None else None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    submission = JobInput(
        request_id,
        model,
        prompt,
        size,
        count,
        quality=quality,
        background=background,
        references=tuple(uploaded),
        output_format=output_format,
        output_compression=output_compression,
        complexity=complexity,
        moderation=moderation,
        input_fidelity=input_fidelity,
        mask=parsed_mask,
        markup=parsed_markup,
    )
    job, created = submit_job(db, user, submission, request.app.state.settings.media_root)
    if not created:
        response.status_code = 200
    return serialize_job(job)


@router.post("/jobs/{job_id}/retry/", status_code=202, dependencies=[Depends(require_csrf)])
def regenerate_job(
    job_id: UUID,
    request: Request,
    response: Response,
    request_id: Annotated[UUID, Form()],
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """用户点击重新生成即提交新任务；网络重试复用同一请求编号，避免双击创建两条。"""
    job, created = retry_job(db, user, job_id, request_id, request.app.state.settings.media_root)
    if not created:
        response.status_code = 200
    return serialize_job(job)


@router.delete("/jobs/{job_id}/", status_code=204, dependencies=[Depends(require_csrf)])
def remove_job(
    job_id: UUID,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """仅删除当前账号的记录及其全部结果图/参考图；生成中任务返回明确冲突提示。"""
    delete_job(db, user, job_id, request.app.state.settings.media_root)
    return Response(status_code=204)


@router.get("/jobs/{job_id}/")
def job_detail(job_id: UUID, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """在用户归属和保留期范围内获取任务，越权与过期统一表现为不存在。"""
    job = db.scalar(visible_jobs(user).options(selectinload(Job.images)).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "生成记录不存在或已过期。")
    return serialize_job(job)


@router.get("/images/{image_id}/")
def image_file(
    image_id: UUID,
    request: Request,
    download: str = "0",
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """验证图片所属任务、有效期及文件存在性后返回文件，管理员可查看全站任务结果。"""
    query = (
        select(GeneratedAsset)
        .join(Job)
        .where(
            GeneratedAsset.id == image_id,
            Job.deleted_at.is_(None),
            Job.expires_at > utc_now(),
        )
    )
    if not user.is_superuser:
        query = query.where(Job.user_id == user.id)
    image = db.scalar(query)
    if image is None:
        raise HTTPException(404, "图片不存在或已过期。")

    path = asset_path(request.app.state.settings.media_root, image)
    try:
        stat_result = path.stat()
    except FileNotFoundError as exc:
        raise HTTPException(404, "图片不存在或已过期。") from exc
    return FileResponse(
        path,
        stat_result=stat_result,
        media_type=image.content_type,
        filename=f"zheguang-{image.id}.{image.extension}" if download == "1" else None,
    )
