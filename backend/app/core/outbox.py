"""Transactional outbox helpers for durable external integration delivery."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.governance import OutboxEvent


def enqueue_outbox(
    db: Session,
    *,
    event_type: str,
    payload: dict,
    dedupe_key: str | None = None,
) -> OutboxEvent:
    if dedupe_key:
        existing = db.scalar(select(OutboxEvent).where(OutboxEvent.dedupe_key == dedupe_key))
        if existing is not None:
            return existing
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type=event_type,
        payload=payload,
        dedupe_key=dedupe_key,
        status="PENDING",
        attempts=0,
        next_attempt_at=datetime.now(UTC),
    )
    db.add(event)
    return event
