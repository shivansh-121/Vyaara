"""Immutable audit log writer."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact_dict, request_id_ctx
from app.models.governance import AuditLog


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, (uuid.UUID, Decimal, date, datetime)):
        return str(value)
    return value


def record_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: object,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    before_state: dict | None = None,
    after_state: dict | None = None,
    reason: str | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_state=redact_dict(_json_safe(before_state)) if before_state is not None else None,
        after_state=redact_dict(_json_safe(after_state)) if after_state is not None else None,
        reason=reason,
        ip_address=ip_address,
        request_id=request_id_ctx.get(),
    )
    db.add(entry)
    return entry
