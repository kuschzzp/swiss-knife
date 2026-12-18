"""任务查询 HTTP 入口；只接收筛选参数，不触发任务重试或生图。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.admin.routes.dependencies import Db, mutation
from app.admin.schemas import JobTemplateInput
from app.admin.services import jobs as service
from app.admin.services.job_templates import publish_job_template
from app.auth.sessions import require_admin
from app.persistence.models import User

router = APIRouter()

JOB_STATUS = Literal["queued", "running", "succeeded", "failed", "uncertain"]


@router.post("/jobs/{job_id}/template/", dependencies=mutation)
def save_job_template(
    job_id: UUID,
    body: JobTemplateInput,
    request: Request,
    db: Db,
    actor: User = Depends(require_admin),
):
    return publish_job_template(job_id, body, db, request.app.state.settings.media_root, actor)


@router.get("/jobs/")
def list_jobs(
    db: Db,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    status: JOB_STATUS | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    channel_id: Annotated[int | None, Query(ge=1)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
    created_from: date | None = None,
    created_to: date | None = None,
):
    """将页码、状态、关键字、渠道和日期范围转交任务查询服务；管理员可查询全站任务，响应包含分页信息而不触发重新生成。"""
    return service.list_jobs(
        db=db,
        page=page,
        status=status,
        q=q,
        channel_id=channel_id,
        user_id=user_id,
        created_from=created_from,
        created_to=created_to,
    )


@router.get("/jobs/{job_id}/")
def job_detail(job_id: UUID, db: Db):
    """管理员按任务 UUID 读取详情和图片入口；任务不存在或已清理时由服务返回 404。"""
    return service.job_detail(job_id=job_id, db=db)
