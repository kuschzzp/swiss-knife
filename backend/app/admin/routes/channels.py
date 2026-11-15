from fastapi import APIRouter, Request, Response
from .dependencies import Db, RecordId, mutation
from ..schemas import ChannelInput
from ..services import channels as service

router = APIRouter()

@router.get("/channels/")

def list_channels(db: Db):
    return service.list_channels(db=db)

@router.post("/channels/", status_code=201, dependencies=mutation)

def create_channel(body: ChannelInput, request: Request, db: Db):
    return service.create_channel(body=body, settings=request.app.state.settings, db=db)

@router.put("/channels/{channel_id}/", dependencies=mutation)

def update_channel(channel_id: RecordId, body: ChannelInput, request: Request, db: Db):
    return service.update_channel(channel_id=channel_id, body=body, settings=request.app.state.settings, db=db)

@router.delete("/channels/{channel_id}/", status_code=204, dependencies=mutation)

def delete_channel(channel_id: RecordId, db: Db):
    service.delete_channel(channel_id=channel_id, db=db)
    return Response(status_code=204)

@router.post("/channels/{channel_id}/discover/", dependencies=mutation)

def discover_channel(channel_id: RecordId, request: Request, db: Db):
    return service.discover_channel(channel_id=channel_id, settings=request.app.state.settings, db=db)
