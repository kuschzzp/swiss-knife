from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def get_record(db: Session, model, record_id: int, *, lock: bool = False):
    record = db.get(model, record_id, with_for_update=lock)
    if record is None:
        raise HTTPException(404, "记录不存在。")
    return record


def apply_fields(record, fields: dict) -> None:
    for name, value in fields.items():
        setattr(record, name, value)


def commit(db: Session, conflict: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, conflict) from None
