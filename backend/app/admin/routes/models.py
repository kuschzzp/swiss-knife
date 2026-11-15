from fastapi import APIRouter, Response
from .dependencies import Db, RecordId, mutation
from ..schemas import ChannelModelsInput, ModelInput
from ..services import models as service

router = APIRouter()

@router.put("/channels/{channel_id}/models/", dependencies=mutation)

def save_channel_models(channel_id: RecordId, body: ChannelModelsInput, db: Db):
    return service.save_channel_models(channel_id=channel_id, body=body, db=db)

@router.get("/models/")

def list_models(db: Db):
    return service.list_models(db=db)

@router.post("/models/", status_code=201, dependencies=mutation)

def create_model(body: ModelInput, db: Db):
    return service.create_model(body=body, db=db)

@router.put("/models/{model_id}/", dependencies=mutation)

def update_model(model_id: RecordId, body: ModelInput, db: Db):
    return service.update_model(model_id=model_id, body=body, db=db)

@router.delete("/models/{model_id}/", status_code=204, dependencies=mutation)

def delete_model(model_id: RecordId, db: Db):
    service.delete_model(model_id=model_id, db=db)
    return Response(status_code=204)
