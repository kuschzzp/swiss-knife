from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .auth import require_csrf, require_user
from .db import get_db, utc_now
from .files import asset_path, read_reference
from .jobs import JobInput, available_models, submit_job, visible_jobs
from .models import GeneratedAsset, ImageModel, Job, PromptTemplate, User

router = APIRouter(prefix="/api")
PAGE_SIZE = 24


def serialize_job(job: Job) -> dict:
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
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_seconds": (
            round((job.finished_at - job.started_at).total_seconds(), 2)
            if job.finished_at and job.started_at else None
        ),
        "has_reference": bool(job.reference_extension),
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "error": job.error,
        "images": images,
    }


@router.get("/models/", dependencies=[Depends(require_user)])
def list_models(db: Session = Depends(get_db)):
    groups: dict[str, list[ImageModel]] = {}
    for model in db.scalars(available_models().order_by(ImageModel.id)):
        groups.setdefault(model.upstream_model, []).append(model)
    ordered = sorted(
        groups.values(),
        key=lambda group: (not any(model.is_default for model in group), group[0].name.casefold(), group[0].id),
    )
    return [{
        "id": group[0].id,
        "name": group[0].name,
        "upstream_model": group[0].upstream_model,
        "supports_reference": any(model.supports_reference for model in group),
        "sizes": list(dict.fromkeys(size for model in group for size in model.sizes)),
        "max_images": max(model.max_images for model in group),
        "quality_options": list(dict.fromkeys(value for model in group for value in model.quality_options)),
        "background_options": list(dict.fromkeys(value for model in group for value in model.background_options)),
        "variants": [{
            "sizes": model.sizes, "max_images": model.max_images,
            "supports_reference": model.supports_reference,
            "quality_options": model.quality_options, "background_options": model.background_options,
        } for model in group],
    } for group in ordered]


@router.get("/templates/", dependencies=[Depends(require_user)])
def list_templates(db: Session = Depends(get_db)):
    templates = db.scalars(
        select(PromptTemplate).where(PromptTemplate.enabled.is_(True)).order_by(PromptTemplate.order, PromptTemplate.id)
    )
    return [
        {
            "id": template.id, "name": template.name, "category": template.category,
            "prompt": template.prompt, "requires_reference": template.requires_reference,
            "example_image_url": f"/api/templates/{template.id}/example/" if template.example_image else None,
        }
        for template in templates
    ]


@router.get("/jobs/")
def list_jobs(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    query = (
        visible_jobs(user).options(selectinload(Job.images))
        .order_by(Job.created_at.desc(), Job.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)
    )
    records = list(db.scalars(query))
    return {
        "items": [serialize_job(job) for job in records[:PAGE_SIZE]],
        "next_page": page + 1 if len(records) > PAGE_SIZE else None,
    }


@router.post("/jobs/", status_code=202, dependencies=[Depends(require_csrf)])
def create_job(
    request: Request,
    response: Response,
    prompt: Annotated[str, Form(max_length=5000)],
    model: Annotated[int, Form(ge=1, le=2**31 - 1)],
    size: Annotated[str, Form(max_length=24)],
    request_id: Annotated[UUID, Form()],
    count: Annotated[int, Form(ge=1, le=10)] = 1,
    quality: Annotated[Literal["auto", "low", "medium", "high"], Form()] = "auto",
    background: Annotated[Literal["auto", "opaque", "transparent"], Form()] = "auto",
    reference: Annotated[UploadFile | None, File()] = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(400, "请输入提示词。")
    try:
        uploaded = read_reference(reference) if reference is not None else None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    submission = JobInput(request_id, model, prompt, size, count, uploaded, quality, background)
    job, created = submit_job(db, user, submission, request.app.state.settings.media_root)
    if not created:
        response.status_code = 200
    return serialize_job(job)


@router.get("/jobs/{job_id}/")
def job_detail(job_id: UUID, user: User = Depends(require_user), db: Session = Depends(get_db)):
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
    query = select(GeneratedAsset).join(Job).where(
        GeneratedAsset.id == image_id, Job.expires_at > utc_now()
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
