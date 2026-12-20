"""Helper functions to persist in-app notifications and trigger push/email adapters when configured."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.outbox import enqueue_outbox
from app.models.auth import Role, User, UserRole
from app.models.governance import Notification


def notify_customer_users(
    db: Session,
    *,
    customer_id: uuid.UUID,
    title: str,
    body: str,
    entity_type: str | None = None,
    entity_id: object | None = None,
    send_email: bool = False,
) -> None:
    users = list(
        db.scalars(
            select(User).where(User.customer_id == customer_id, User.is_active.is_(True))
        ).all()
    )
    for u in users:
        db.add(
            Notification(
                recipient_user_id=u.id,
                channel="IN_APP",
                title=title[:200],
                body=body,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
            )
        )
        if send_email:
            enqueue_outbox(
                db,
                event_type="EMAIL",
                payload={
                    "to_email": u.email,
                    "subject": title[:180],
                    "body": body,
                    "entity_type": entity_type,
                    "entity_id": str(entity_id) if entity_id is not None else None,
                },
                dedupe_key=f"email:{entity_type}:{entity_id}:{u.id}:{title}",
            )

    if users:
        enqueue_outbox(
            db,
            event_type="PUSH",
            payload={
                "user_ids": [str(u.id) for u in users],
                "title": title,
                "body": body,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id is not None else None,
            },
            dedupe_key=f"push:{entity_type}:{entity_id}:{title}",
        )


def notify_roles(
    db: Session,
    *,
    role_codes: list[str],
    title: str,
    body: str,
    entity_type: str | None = None,
    entity_id: object | None = None,
) -> None:
    user_ids = set(
        db.scalars(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.code.in_(role_codes), User.is_active.is_(True))
        ).all()
    )
    for uid in user_ids:
        db.add(
            Notification(
                recipient_user_id=uid,
                channel="IN_APP",
                title=title[:200],
                body=body,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
            )
        )
    if user_ids:
        enqueue_outbox(
            db,
            event_type="PUSH",
            payload={
                "user_ids": [str(uid) for uid in user_ids],
                "title": title,
                "body": body,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id is not None else None,
            },
            dedupe_key=f"push:{entity_type}:{entity_id}:{title}",
        )
