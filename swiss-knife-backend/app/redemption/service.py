"""一次性兑换与永久账本；检查、码归属和入账在同一事务内完成。"""

import hashlib
import re

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.sessions import session_payload
from app.generation.quota import lock_generation_user
from app.persistence.database import utc_now
from app.persistence.models import CreditEntry, RedemptionCode, User
from app.redemption.balance import lock_balance, record_entry
from app.redemption.schemas import iso

PAGE_SIZE = 20


def normalize_code(value: str) -> str:
    normalized = re.sub(r"[\s-]+", "", value).upper()
    if not re.fullmatch(r"[A-Z2-7]{32}", normalized):
        raise HTTPException(400, "兑换码格式不正确，请检查后重试。")
    return normalized


def code_digest(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("ascii")).hexdigest()


def redeem(db: Session, user: User, value: str) -> dict:
    normalized = normalize_code(value)
    user = lock_generation_user(db, user)
    if user.is_superuser:
        raise HTTPException(403, "管理员生成不限额，无需兑换。")
    code = db.scalar(
        select(RedemptionCode)
        .where(RedemptionCode.digest == code_digest(normalized))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if code is None:
        raise HTTPException(400, "兑换码不存在，请检查后重试。")
    repeated = code.redeemed_by == user.id
    if not repeated:
        if code.redeemed_at:
            raise HTTPException(409, "此兑换码已被使用。")
        if code.revoked_at:
            raise HTTPException(400, "此兑换码已作废。")
        if code.expires_at <= utc_now():
            raise HTTPException(400, "此兑换码已过期。")
        balance = lock_balance(db, user.id)
        # JS 精确整数和数据库 BIGINT 共用上限；拒绝而非截断到账数量。
        if balance.balance + code.amount > 2**53 - 1:
            raise HTTPException(409, "账号余额已达上限，请联系管理员。")
        balance.balance += code.amount
        code.redeemed_by = user.id
        code.redeemed_at = utc_now()
        record_entry(db, balance, "redeem", str(code.id), code.amount)
    db.commit()
    return {
        "amount": code.amount,
        "redeemed_at": iso(code.redeemed_at),
        "already_redeemed": repeated,
        "session": session_payload(db, user),
    }


def entries(db: Session, user: User, page: int) -> dict:
    query = select(CreditEntry).where(CreditEntry.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(CreditEntry.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    )
    return {
        "items": [
            {
                "id": row.id,
                "kind": row.kind,
                "amount": row.amount,
                "reserved_change": row.reserved_change,
                "balance_after": row.balance_after,
                "reserved_after": row.reserved_after,
                "created_at": iso(row.created_at),
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
    }
