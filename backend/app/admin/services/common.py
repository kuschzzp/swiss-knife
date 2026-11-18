"""后台服务共用的记录读取、字段赋值与完整性冲突转换。"""

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def get_record(db: Session, model, record_id: int, *, lock: bool = False):
    """按主键读取记录，缺失时统一返回 404；修改并发敏感记录时由调用者显式加行锁。"""
    record = db.get(model, record_id, with_for_update=lock)
    if record is None:
        raise HTTPException(404, "记录不存在。")
    return record


def apply_fields(record, fields: dict) -> None:
    """仅应用已经输入契约验证过的字段；调用者控制提交时机。"""
    for name, value in fields.items():
        setattr(record, name, value)


def commit(db: Session, conflict: str) -> None:
    """提交事务；完整性约束冲突先回滚，再转换为不泄漏数据库细节的 409。"""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, conflict) from None
