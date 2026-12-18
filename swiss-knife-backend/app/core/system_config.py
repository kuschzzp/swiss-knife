"""每次在当前事务读取动态配置，Web 与 Worker 无需重启即可使用新规则。"""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.persistence.models import SystemConfig

DEFAULT_IMAGE_RETENTION_DAYS = 7


def public_settings(db: Session) -> dict:
    config = db.get(SystemConfig, 1, populate_existing=True)
    return {
        "image_retention_days": config.image_retention_days
        if config
        else DEFAULT_IMAGE_RETENTION_DAYS,
        "login_captcha_enabled": config.login_captcha_enabled if config else True,
        "register_captcha_enabled": config.register_captcha_enabled if config else True,
    }


def captcha_enabled(db: Session, *, registration: bool = False) -> bool:
    config = db.get(SystemConfig, 1, populate_existing=True)
    if config is None:
        return True
    return config.register_captcha_enabled if registration else config.login_captcha_enabled


def retention_days(db: Session) -> int:
    config = db.get(SystemConfig, 1, populate_existing=True)
    return config.image_retention_days if config else DEFAULT_IMAGE_RETENTION_DAYS


def image_retention(db: Session) -> timedelta:
    return timedelta(days=retention_days(db))
