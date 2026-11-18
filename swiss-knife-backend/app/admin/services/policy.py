"""配额策略服务：更新全站配置，不直接修改用户已用量或任务预留额度。"""

from sqlalchemy.orm import Session

from app.admin.schemas import PolicyInput
from app.admin.serializers import serialize_policy
from app.admin.services.common import apply_fields, get_record
from app.persistence.models import StudioPolicy


def read_policy(db: Session):
    """读取站点唯一策略记录。"""
    return serialize_policy(get_record(db, StudioPolicy, 1))


def write_policy(body: PolicyInput, db: Session):
    """对策略行加锁后提交新额度，已提交任务的额度预留不会在此重算。"""
    policy = get_record(db, StudioPolicy, 1, lock=True)
    apply_fields(policy, body.model_dump())
    db.commit()
    return serialize_policy(policy)
