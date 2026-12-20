"""Background worker checks: rate expiry alerts, quotation expiry transitions, and integration health."""

import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging
from app.core.messaging import dispatch_email, dispatch_push_to_users
from app.models.auth import Role, User, UserRole
from app.models.governance import Notification, OutboxEvent
from app.models.pricing import Quotation, RateCard
from app.models.shipment import Container

logger = logging.getLogger("vyaara.worker")


def process_outbox_once() -> dict[str, int]:
    now = datetime.now(UTC)
    processed = {"sent": 0, "failed": 0, "skipped": 0}
    with SessionLocal() as db:
        events = list(
            db.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.status.in_(["PENDING", "FAILED"]),
                    OutboxEvent.next_attempt_at <= now,
                )
                .order_by(OutboxEvent.created_at)
                .limit(100)
            ).all()
        )
        for event in events:
            event.status = "PROCESSING"
            event.attempts += 1
            db.commit()
            try:
                if event.event_type == "EMAIL":
                    result = dispatch_email(
                        db,
                        to_email=event.payload["to_email"],
                        subject=event.payload["subject"],
                        body=event.payload["body"],
                        entity_type=event.payload.get("entity_type"),
                        entity_id=event.payload.get("entity_id"),
                    )
                elif event.event_type == "PUSH":
                    result = dispatch_push_to_users(
                        db,
                        user_ids=event.payload["user_ids"],
                        title=event.payload["title"],
                        body=event.payload["body"],
                        entity_type=event.payload.get("entity_type"),
                        entity_id=event.payload.get("entity_id"),
                    )
                else:
                    event.status = "FAILED"
                    event.last_error = f"Unsupported outbox event type: {event.event_type}"
                    processed["failed"] += 1
                    db.commit()
                    continue

                if result == "SENT":
                    event.status = "SENT"
                    event.last_error = None
                    processed["sent"] += 1
                elif result in {"PENDING_AUTHORIZED_CREDENTIALS", "NO_RECIPIENTS", "NO_REGISTERED_DEVICES"}:
                    event.status = "SKIPPED"
                    event.last_error = result
                    processed["skipped"] += 1
                else:
                    event.status = "FAILED"
                    event.last_error = result
                    event.next_attempt_at = now + timedelta(minutes=min(60, 2**event.attempts))
                    processed["failed"] += 1
                db.commit()
            except Exception as exc:
                db.rollback()
                logger.exception("Outbox event processing failed")
                event.status = "FAILED"
                event.last_error = str(exc)
                event.next_attempt_at = now + timedelta(minutes=min(60, 2**event.attempts))
                processed["failed"] += 1
                db.commit()
    return processed


def run_periodic_checks_once() -> dict[str, int]:
    """Run one deterministic maintenance pass (safe to invoke from tests or scheduler)."""
    now_dt = datetime.now(UTC)
    today = now_dt.date()
    soon = today + timedelta(days=7)
    expired_quotes = 0
    expiring_rates = 0
    detention_alerts = 0

    with SessionLocal() as db:
        # Mark expired open quotations automatically
        open_quotes = db.scalars(
            select(Quotation).where(
                Quotation.offer_status.in_(["DRAFT", "PENDING_APPROVAL", "APPROVED_INTERNAL", "SENT"]),
                Quotation.valid_until < today,
            )
        ).all()
        for q in open_quotes:
            q.offer_status = "EXPIRED"
            q.is_confirmed_offer = False
            expired_quotes += 1

        # Notify operations/sales on rate cards expiring within 7 days
        rates = db.scalars(
            select(RateCard).where(RateCard.is_active.is_(True), RateCard.valid_to <= soon, RateCard.valid_to >= today)
        ).all()
        if rates:
            staff_ids = list(
                db.scalars(
                    select(User.id)
                    .join(UserRole, UserRole.user_id == User.id)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(Role.code.in_(["SALES_EXEC", "OPERATIONS_MANAGER", "COMPANY_ADMIN"]))
                ).all()
            )
            for rate in rates:
                expiring_rates += 1
                for uid in staff_ids:
                    existing = db.scalar(
                        select(Notification).where(
                            Notification.recipient_user_id == uid,
                            Notification.entity_type == "rate_card",
                            Notification.entity_id == str(rate.id),
                        )
                    )
                    if existing is None:
                        db.add(
                            Notification(
                                recipient_user_id=uid,
                                channel="IN_APP",
                                title=f"Rate card expiring soon: {rate.rate_code}",
                                body=f"Rate card {rate.rate_code} ({rate.source_name}) expires on {rate.valid_to}.",
                                entity_type="rate_card",
                                entity_id=str(rate.id),
                            )
                        )

        # Detention free-days breach alerts for POL/POD containers
        containers = db.scalars(select(Container)).all()
        ops_ids = list(
            db.scalars(
                select(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(Role.code.in_(["OPERATIONS_MANAGER", "COMPANY_ADMIN"]))
            ).all()
        )
        for cont in containers:
            pol_over = False
            pod_over = False
            if cont.gate_out_empty_at and cont.gate_in_pol_at is None:
                gout = cont.gate_out_empty_at if cont.gate_out_empty_at.tzinfo else cont.gate_out_empty_at.replace(tzinfo=UTC)
                if (now_dt - gout).days > cont.free_days_pol:
                    pol_over = True
            if cont.discharged_pod_at and cont.empty_returned_at is None:
                dis = cont.discharged_pod_at if cont.discharged_pod_at.tzinfo else cont.discharged_pod_at.replace(tzinfo=UTC)
                if (now_dt - dis).days > cont.free_days_pod:
                    pod_over = True
            if pol_over or pod_over:
                detention_alerts += 1
                phase = "POD empty return" if pod_over else "POL gate-in"
                for uid in ops_ids:
                    existing = db.scalar(
                        select(Notification).where(
                            Notification.recipient_user_id == uid,
                            Notification.entity_type == "container_detention",
                            Notification.entity_id == str(cont.id),
                        )
                    )
                    if existing is None:
                        db.add(
                            Notification(
                                recipient_user_id=uid,
                                channel="IN_APP",
                                title=f"Detention Free-Days Exceeded: {cont.container_number}",
                                body=f"Container {cont.container_number} exceeded {phase} free-days limit.",
                                entity_type="container_detention",
                                entity_id=str(cont.id),
                            )
                        )
        db.commit()

    return {
        "expired_quotations": expired_quotes,
        "expiring_rate_cards": expiring_rates,
        "detention_alerts": detention_alerts,
    }


def main() -> None:
    settings = get_settings()
    settings.assert_production_safety()
    configure_logging()
    logger.info("Background worker started.")
    while True:
        try:
            summary = run_periodic_checks_once()
            outbox_summary = process_outbox_once()
            logger.info(
                "Periodic check completed",
                extra={"extra_fields": {**summary, "outbox": outbox_summary}},
            )
        except Exception:
            logger.exception("Periodic worker check failed")
        time.sleep(300)


if __name__ == "__main__":
    main()
