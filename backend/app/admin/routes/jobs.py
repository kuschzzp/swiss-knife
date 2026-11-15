from datetime import date
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Query
from .dependencies import Db
from ..services import jobs as service

router = APIRouter()

JOB_STATUS = Literal["queued", "running", "succeeded", "failed", "uncertain"]

@router.get("/jobs/")

def list_jobs(
    db: Db,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    status: JOB_STATUS | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    channel_id: Annotated[int | None, Query(ge=1)] = None,
    created_from: date | None = None,
    created_to: date | None = None,
):
    return service.list_jobs(db=db, page=page, status=status, q=q, channel_id=channel_id, created_from=created_from, created_to=created_to)

@router.get("/jobs/{job_id}/")

def job_detail(job_id: UUID, db: Db):
    return service.job_detail(job_id=job_id, db=db)
