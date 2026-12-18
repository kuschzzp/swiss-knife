"""将任务发布为公共模板：锁定来源、复制长期文件，失败补偿，重复请求幂等。"""

from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.admin.schemas import JobTemplateInput
from app.admin.serializers import serialize_template
from app.admin.services.events import record_event
from app.library.templates import sync_template
from app.media.files import asset_path, reference_paths, write_private_file
from app.media.template_files import remove_media
from app.persistence.database import utc_now
from app.persistence.models import Job, PromptTemplate, User


def publish_job_template(
    job_id: UUID, body: JobTemplateInput, db: Session, root: Path, actor: User
) -> dict:
    job = db.scalar(
        select(Job).where(Job.id == job_id).options(selectinload(Job.images)).with_for_update()
    )
    existing = db.scalar(select(PromptTemplate).where(PromptTemplate.source_job_id == str(job_id)))
    if existing:
        return serialize_template(existing)
    if job is None or job.deleted_at or (job.expires_at and job.expires_at <= utc_now()):
        raise HTTPException(404, "任务不存在或图片已过期，无法保存模板。")
    if job.status != Job.Status.SUCCEEDED or not job.images:
        raise HTTPException(409, "只能将有生成结果的成功任务保存为模板。")
    if db.scalar(select(PromptTemplate.id).where(PromptTemplate.name == body.name)):
        raise HTTPException(409, "模板名称已存在，请换一个名称。")
    copied: list[dict] = []
    try:
        results, references = [], []
        sources = [(asset_path(root, image), "result", results) for image in job.images] + [
            (path, "reference", references) for path in reference_paths(root, job)
        ]
        for source, role, destination in sources:
            data = source.read_bytes()
            with Image.open(BytesIO(data)) as image:
                width, height = image.size
                image.verify()
            filename = f"{uuid4().hex}{source.suffix}"
            metadata = {"filename": filename, "width": width, "height": height, "role": role}
            copied.append(metadata)
            write_private_file(root / "templates" / filename, data)
            destination.append(metadata)
        template = PromptTemplate(
            name=body.name,
            category=body.category,
            prompt=body.prompt,
            requires_reference=bool(references),
            enabled=True,
            source_job_id=str(job_id),
            result_images=results,
            reference_images=references,
        )
        db.add(template)
        db.flush()
        sync_template(db, template)
        record_event(
            db,
            actor,
            "template",
            template.id,
            "template.publish_job",
            {},
            {
                "source_job_id": str(job_id),
                "result_count": len(results),
                "reference_count": len(references),
            },
        )
        db.commit()
        return serialize_template(template)
    except IntegrityError:
        db.rollback()
        remove_media(root, copied)
        existing = db.scalar(
            select(PromptTemplate).where(PromptTemplate.source_job_id == str(job_id))
        )
        if existing:
            return serialize_template(existing)
        raise HTTPException(409, "模板名称已存在，请换一个名称。") from None
    except FileNotFoundError:
        db.rollback()
        remove_media(root, copied)
        raise HTTPException(409, "任务的结果图或参考图已被清理，未发布模板。") from None
    except OSError:
        db.rollback()
        remove_media(root, copied)
        raise HTTPException(503, "图片暂时无法保存，请稍后重试。模板尚未发布。") from None
    except Exception:
        db.rollback()
        remove_media(root, copied)
        raise
