"""管理员发码、查询和作废；普通列表与审计不包含完整兑换码。"""

import hashlib
import secrets
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.admin.services.events import record_event
from app.core.security import decrypt_key, encrypt_key
from app.generation.quota import lock_policy
from app.persistence.database import utc_now
from app.persistence.models import RedemptionBatch, RedemptionCode, User
from app.persistence.queries import literal_contains_pattern
from app.redemption.schemas import BatchInput, iso
from app.redemption.service import PAGE_SIZE, code_digest

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def batch_payload(batch: RedemptionBatch) -> dict:
    return {
        "id": str(batch.id),
        "note": batch.note,
        "count": batch.count,
        "amount": batch.amount,
        "expires_at": iso(batch.expires_at),
        "created_at": iso(batch.created_at),
    }


def create_batch(db: Session, actor: User, body: BatchInput, key: str) -> dict:
    fingerprint = hashlib.sha256(body.model_dump_json(exclude={"request_id"}).encode()).hexdigest()
    lock_policy(db)
    previous = db.scalar(
        select(RedemptionBatch).where(
            RedemptionBatch.actor_id == actor.id, RedemptionBatch.request_id == body.request_id
        )
    )
    if previous:
        if previous.fingerprint != fingerprint:
            raise HTTPException(409, "请求编号已用于其他生成参数，请重新打开生成窗口。")
        return batch_payload(previous)
    if body.expires_at <= utc_now():
        raise HTTPException(422, "兑换截止时间必须晚于当前时间。")
    if any(ord(char) < 32 for char in body.note):
        raise HTTPException(422, "批次备注不能包含控制字符。")
    batch = RedemptionBatch(
        actor_id=actor.id,
        request_id=body.request_id,
        fingerprint=fingerprint,
        note=body.note,
        count=body.count,
        amount=body.amount,
        expires_at=body.expires_at,
    )
    db.add(batch)
    db.flush()
    for _ in range(body.count):
        raw = "".join(secrets.choice(ALPHABET) for _ in range(32))
        formatted = "-".join(raw[index : index + 4] for index in range(0, 32, 4))
        db.add(
            RedemptionCode(
                batch_id=batch.id,
                digest=code_digest(raw),
                ciphertext=encrypt_key(formatted, key),
                masked_code=f"{raw[:4]}-••••-••••-{raw[-4:]}",
                amount=body.amount,
                expires_at=body.expires_at,
            )
        )
    record_event(
        db,
        actor,
        "redemption",
        actor.id,
        "redemption.generate",
        {},
        {"batch_id": str(batch.id), "count": body.count, "amount": body.amount},
    )
    db.commit()
    return batch_payload(batch)


def status_of(code: RedemptionCode, now) -> str:
    if code.redeemed_at:
        return "redeemed"
    if code.revoked_at:
        return "revoked"
    return "expired" if code.expires_at <= now else "available"


def list_codes(db: Session, page: int, q: str, status: str | None) -> dict:
    query = (
        select(RedemptionCode, RedemptionBatch.note, User.username)
        .join(RedemptionBatch, RedemptionCode.batch_id == RedemptionBatch.id)
        .outerjoin(User, User.id == RedemptionCode.redeemed_by)
    )
    if q.strip():
        pattern = literal_contains_pattern(q.strip())
        query = query.where(
            or_(
                RedemptionBatch.note.ilike(pattern, escape="\\"),
                User.username.ilike(pattern, escape="\\"),
            )
        )
    now = utc_now()
    if status == "redeemed":
        query = query.where(RedemptionCode.redeemed_at.is_not(None))
    elif status == "revoked":
        query = query.where(RedemptionCode.revoked_at.is_not(None))
    elif status in ("available", "expired"):
        query = query.where(
            RedemptionCode.redeemed_at.is_(None), RedemptionCode.revoked_at.is_(None)
        )
        query = query.where(
            RedemptionCode.expires_at > now
            if status == "available"
            else RedemptionCode.expires_at <= now
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(
        query.order_by(RedemptionCode.created_at.desc(), RedemptionCode.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    return {
        "items": [
            {
                "id": str(code.id),
                "batch_id": str(code.batch_id),
                "note": note,
                "masked_code": code.masked_code,
                "amount": code.amount,
                "status": status_of(code, now),
                "expires_at": iso(code.expires_at),
                "redeemed_by": username,
                "redeemed_at": iso(code.redeemed_at),
                "created_at": iso(code.created_at),
            }
            for code, note, username in rows
        ],
        "total": total,
        "page": page,
        "page_size": PAGE_SIZE,
    }


def batch_delivery(db: Session, batch_id: UUID, key: str) -> dict:
    batch = db.get(RedemptionBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "兑换批次不存在。")
    codes = db.scalars(
        select(RedemptionCode)
        .where(
            RedemptionCode.batch_id == batch_id,
            RedemptionCode.redeemed_at.is_(None),
            RedemptionCode.revoked_at.is_(None),
            RedemptionCode.expires_at > utc_now(),
        )
        .order_by(RedemptionCode.created_at, RedemptionCode.id)
    )
    return {
        "batch": batch_payload(batch),
        "codes": [
            {
                "id": str(code.id),
                "code": decrypt_key(code.ciphertext, key),
                "amount": code.amount,
                "expires_at": iso(code.expires_at),
            }
            for code in codes
        ],
    }


def code_delivery(db: Session, code_id: UUID, key: str) -> dict:
    code = db.get(RedemptionCode, code_id)
    if code is None:
        raise HTTPException(404, "兑换码不存在。")
    if status_of(code, utc_now()) != "available":
        raise HTTPException(409, "兑换码已使用、过期或作废，请刷新列表。")
    return {"code": decrypt_key(code.ciphertext, key)}


def revoke(db: Session, actor: User, code_id: UUID) -> dict:
    code = db.scalar(
        select(RedemptionCode)
        .where(RedemptionCode.id == code_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if code is None:
        raise HTTPException(404, "兑换码不存在。")
    if code.revoked_at:
        return {"revoked": True}
    if status_of(code, utc_now()) != "available":
        raise HTTPException(409, "兑换码已使用或过期，请刷新列表。")
    code.revoked_by, code.revoked_at = actor.id, utc_now()
    record_event(
        db,
        actor,
        "redemption",
        actor.id,
        "redemption.revoke",
        {},
        {"code_id": str(code.id), "batch_id": str(code.batch_id)},
    )
    db.commit()
    return {"revoked": True}
