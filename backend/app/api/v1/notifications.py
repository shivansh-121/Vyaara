"""In-app notifications and mobile push device token endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, get_current_actor
from app.models.governance import DeviceToken, Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class DeviceTokenIn(BaseModel):
    platform: str = Field(pattern=r"^(ANDROID|IOS|WEB)$")
    token: str = Field(min_length=8, max_length=512)


@router.get("")
def list_my_notifications(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(Notification)
        .where(Notification.recipient_user_id == actor.user.id)
        .order_by(desc(Notification.created_at))
        .limit(50)
    ).all()
    return [
        {
            "id": str(n.id),
            "channel": n.channel,
            "title": n.title,
            "body": n.body,
            "entity_type": n.entity_type,
            "entity_id": n.entity_id,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict:
    n = db.get(Notification, notification_id)
    if n is None or n.recipient_user_id != actor.user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": str(n.id), "is_read": True}


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def register_push_device(
    payload: DeviceTokenIn,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict:
    existing = db.scalar(select(DeviceToken).where(DeviceToken.token == payload.token))
    if existing is None:
        dev = DeviceToken(
            user_id=actor.user.id,
            platform=payload.platform,
            token=payload.token,
            is_active=True,
        )
        db.add(dev)
        db.flush()
    else:
        existing.user_id = actor.user.id
        existing.platform = payload.platform
        existing.is_active = True
        dev = existing
    db.commit()
    return {"id": str(dev.id), "platform": dev.platform, "is_active": dev.is_active}


@router.delete("/devices/{token}")
def deactivate_push_device(
    token: str,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict:
    dev = db.scalar(select(DeviceToken).where(DeviceToken.token == token, DeviceToken.user_id == actor.user.id))
    if dev is not None:
        dev.is_active = False
        db.commit()
    return {"status": "ok"}
