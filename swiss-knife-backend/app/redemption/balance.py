"""余额行锁及流水写入；由调用方统一提交，不反向获取策略、用户或任务锁。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.database import upsert_insert
from app.persistence.models import CreditBalance, CreditEntry


def lock_balance(db: Session, user_id: int) -> CreditBalance:
    db.execute(
        upsert_insert(db, CreditBalance)
        .values(user_id=user_id, balance=0, reserved=0)
        .on_conflict_do_nothing(index_elements=[CreditBalance.user_id])
    )
    return db.scalar(
        select(CreditBalance)
        .where(CreditBalance.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def record_entry(
    db: Session, balance: CreditBalance, kind: str, reference: str, amount: int, reserved: int = 0
) -> None:
    db.add(
        CreditEntry(
            user_id=balance.user_id,
            kind=kind,
            reference=reference,
            amount=amount,
            reserved_change=reserved,
            balance_after=balance.balance,
            reserved_after=balance.reserved,
        )
    )
