from fastapi import APIRouter
from .dependencies import Db, mutation
from ..schemas import PolicyInput
from ..services import policy as service

router = APIRouter()

@router.get("/policy/")

def read_policy(db: Db):
    return service.read_policy(db=db)

@router.put("/policy/", dependencies=mutation)

def write_policy(body: PolicyInput, db: Db):
    return service.write_policy(body=body, db=db)
