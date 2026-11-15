from fastapi import APIRouter
from .dependencies import Db
from ..services import dashboard as service

router = APIRouter()

@router.get("/dashboard/")

def dashboard(db: Db):
    return service.dashboard(db=db)
