"""External SMTP email and mobile push (FCM) delivery adapters with safe pending states."""

import logging
import smtplib
import uuid
from collections.abc import Iterable
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.governance import DeviceToken, IntegrationLog

logger = logging.getLogger("vyaara.messaging")


def dispatch_email(
    db: Session,
    *,
    to_email: str,
    subject: str,
    body: str,
    entity_type: str | None = None,
    entity_id: object | None = None,
) -> str:
    """Send transactional email when SMTP_ENABLED=true; otherwise log pending external credentials safely."""
    settings = get_settings()
    if not settings.smtp_enabled or not settings.smtp_host or not settings.smtp_from_email:
        db.add(
            IntegrationLog(
                provider="SMTP",
                direction="OUTBOUND",
                endpoint=settings.smtp_host or "unconfigured",
                status="PENDING_AUTHORIZED_CREDENTIALS",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"to": to_email, "subject": subject},
                error_message="SMTP_ENABLED=false or SMTP host/from address missing; email not sent externally.",
            )
        )
        return "PENDING_AUTHORIZED_CREDENTIALS"

    msg = EmailMessage()
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
        db.add(
            IntegrationLog(
                provider="SMTP",
                direction="OUTBOUND",
                endpoint=settings.smtp_host,
                status="SENT",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"to": to_email, "subject": subject},
            )
        )
        return "SENT"
    except Exception as exc:
        logger.warning("SMTP dispatch failed for %s: %s", to_email, exc)
        db.add(
            IntegrationLog(
                provider="SMTP",
                direction="OUTBOUND",
                endpoint=settings.smtp_host,
                status="FAILED",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"to": to_email, "subject": subject},
                error_message=str(exc),
            )
        )
        return "FAILED"


def dispatch_push_to_users(
    db: Session,
    *,
    user_ids: Iterable[uuid.UUID | str],
    title: str,
    body: str,
    entity_type: str | None = None,
    entity_id: object | None = None,
) -> str:
    """Deliver FCM push notifications to registered user devices when FCM_ENABLED=true."""
    id_list = [u if isinstance(u, uuid.UUID) else uuid.UUID(str(u)) for u in user_ids]
    if not id_list:
        return "NO_RECIPIENTS"

    tokens = list(
        db.scalars(
            select(DeviceToken).where(DeviceToken.user_id.in_(id_list), DeviceToken.is_active.is_(True))
        ).all()
    )
    if not tokens:
        return "NO_REGISTERED_DEVICES"

    settings = get_settings()
    if not settings.fcm_enabled or not settings.fcm_server_key:
        db.add(
            IntegrationLog(
                provider="FCM",
                direction="OUTBOUND",
                endpoint=settings.fcm_endpoint_url,
                status="PENDING_AUTHORIZED_CREDENTIALS",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"device_count": len(tokens), "title": title},
                error_message="FCM_ENABLED=false or FCM_SERVER_KEY missing; in-app notification saved without remote push.",
            )
        )
        return "PENDING_AUTHORIZED_CREDENTIALS"

    try:
        resp = httpx.post(
            settings.fcm_endpoint_url,
            headers={"Authorization": f"key={settings.fcm_server_key}"},
            json={
                "registration_ids": [t.token for t in tokens],
                "notification": {"title": title[:160], "body": body[:240]},
                "data": {
                    "entity_type": entity_type or "",
                    "entity_id": str(entity_id) if entity_id is not None else "",
                },
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        db.add(
            IntegrationLog(
                provider="FCM",
                direction="OUTBOUND",
                endpoint=settings.fcm_endpoint_url,
                status="SENT",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"device_count": len(tokens), "title": title},
            )
        )
        return "SENT"
    except Exception as exc:
        logger.warning("FCM push failed: %s", exc)
        db.add(
            IntegrationLog(
                provider="FCM",
                direction="OUTBOUND",
                endpoint=settings.fcm_endpoint_url,
                status="FAILED",
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                raw_payload={"device_count": len(tokens), "title": title},
                error_message=str(exc),
            )
        )
        return "FAILED"
