"""管理记录与业务修改共享事务，查询时只返回明确允许的元数据。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.models import AdminEvent, User


def record_event(
    db: Session,
    actor: User,
    target: str,
    target_id: int,
    action: str,
    before: dict,
    after: dict,
    reason: str = "",
) -> None:
    db.add(
        AdminEvent(
            actor_id=actor.id,
            target_type=target,
            target_id=target_id,
            action=action,
            before=before,
            after=after,
            reason=reason,
        )
    )


def list_events(
    db: Session, *, user_id: int | None = None, quota_only: bool = False, limit: int = 20
) -> list[dict]:
    query = select(AdminEvent, User.username).join(User, User.id == AdminEvent.actor_id)
    if user_id is not None:
        query = query.where(AdminEvent.target_type == "user", AdminEvent.target_id == user_id)
    if quota_only:
        query = query.where(AdminEvent.action.in_(("policy.update", "quota.update")))
    rows = db.execute(query.order_by(AdminEvent.id.desc()).limit(limit)).all()
    return [
        {
            "id": event.id,
            "actor": username,
            "target_type": event.target_type,
            "target_id": event.target_id,
            "action": event.action,
            "before": event.before,
            "after": event.after,
            "reason": event.reason,
            "created_at": event.created_at.isoformat(),
        }
        for event, username in rows
    ]
