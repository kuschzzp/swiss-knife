"""动态系统配置的管理员入口；写入与管理记录在同一事务提交。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.admin.routes.dependencies import Db, mutation
from app.admin.schemas import SystemConfigInput
from app.admin.services.events import record_event
from app.auth.sessions import require_admin
from app.persistence.models import SystemConfig, User

router = APIRouter()


def serialize(config: SystemConfig) -> dict:
    return {
        "image_retention_days": config.image_retention_days,
        "login_captcha_enabled": config.login_captcha_enabled,
        "register_captcha_enabled": config.register_captcha_enabled,
        "version": config.version,
    }


@router.get("/system/")
def read_system(db: Db):
    return serialize(db.get(SystemConfig, 1))


@router.put("/system/", dependencies=mutation)
def update_system(body: SystemConfigInput, db: Db, actor: User = Depends(require_admin)):
    config = db.scalar(select(SystemConfig).where(SystemConfig.id == 1).with_for_update())
    if config.version != body.expected_version:
        raise HTTPException(409, "系统配置已被修改，请重新加载后保存。")
    before = serialize(config)
    changes = body.model_dump(exclude={"expected_version"}, exclude_none=True)
    if any(getattr(config, name) != value for name, value in changes.items()):
        for name, value in changes.items():
            setattr(config, name, value)
        config.version += 1
        record_event(db, actor, "system", 1, "system.update", before, serialize(config))
        db.commit()
    return serialize(config)
