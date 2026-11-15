"""Policy administration use cases."""
from sqlalchemy.orm import Session
from ...models import StudioPolicy
from ..schemas import PolicyInput
from ..serializers import serialize_policy
from .common import get_record, apply_fields


def read_policy(db: Session):
    return serialize_policy(get_record(db, StudioPolicy, 1))


def write_policy(body: PolicyInput, db: Session):
    policy = get_record(db, StudioPolicy, 1, lock=True)
    apply_fields(policy, body.model_dump())
    db.commit()
    return serialize_policy(policy)
