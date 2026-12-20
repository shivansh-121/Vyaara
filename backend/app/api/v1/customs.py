"""Customs coordination, Indian export compliance checklists, and authorized filing workflow routes."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, require_permissions
from app.models.customs import CustomsChecklist, CustomsRecord
from app.models.governance import IntegrationLog
from app.models.shipment import Shipment
from app.schemas.customs import CustomsChecklistOut, CustomsChecklistUpdate, CustomsRecordOut, CustomsRecordUpdate

router = APIRouter(prefix="/customs", tags=["Customs Coordination"])


def _get_customs_by_shipment(db: Session, shipment_id: uuid.UUID) -> CustomsRecord:
    rec = db.scalar(
        select(CustomsRecord)
        .options(selectinload(CustomsRecord.checklists))
        .where(CustomsRecord.shipment_id == shipment_id)
    )
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customs record not found for shipment.")
    return rec


@router.get("", response_model=list[CustomsRecordOut])
def list_customs_records(
    actor: AuthenticatedActor = Depends(require_permissions("customs:read")),
    db: Session = Depends(get_db),
) -> list[CustomsRecord]:
    stmt = select(CustomsRecord).options(selectinload(CustomsRecord.checklists)).order_by(CustomsRecord.updated_at.desc())
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.join(Shipment, Shipment.id == CustomsRecord.shipment_id).where(
            Shipment.customer_id == actor.user.customer_id
        )
    return list(db.scalars(stmt).all())


@router.get("/shipments/{shipment_id}", response_model=CustomsRecordOut)
def get_shipment_customs(
    shipment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("customs:read")),
    db: Session = Depends(get_db),
) -> CustomsRecord:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    actor.ensure_customer_access(shipment.customer_id)
    return _get_customs_by_shipment(db, shipment_id)


@router.patch("/shipments/{shipment_id}", response_model=CustomsRecordOut)
def update_customs_record(
    shipment_id: uuid.UUID,
    payload: CustomsRecordUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("customs:write")),
    db: Session = Depends(get_db),
) -> CustomsRecord:
    rec = _get_customs_by_shipment(db, shipment_id)
    before = {"clearance_status": rec.clearance_status, "shipping_bill_number": rec.shipping_bill_number}
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rec, k, v)
    rec.updated_by = actor.user.id

    record_audit_log(
        db,
        action="CUSTOMS_RECORD_UPDATED",
        entity_type="customs_record",
        entity_id=rec.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state=before,
        after_state={
            "clearance_status": rec.clearance_status,
            "shipping_bill_number": rec.shipping_bill_number,
            "leo_number": rec.leo_number,
        },
        ip_address=actor.ip_address,
    )
    db.commit()
    return _get_customs_by_shipment(db, shipment_id)


@router.post("/shipments/{shipment_id}/checklist/{item_code}", response_model=CustomsChecklistOut)
def update_checklist_item(
    shipment_id: uuid.UUID,
    item_code: str,
    payload: CustomsChecklistUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("customs:write")),
    db: Session = Depends(get_db),
) -> CustomsChecklist:
    rec = _get_customs_by_shipment(db, shipment_id)
    item = db.scalar(
        select(CustomsChecklist).where(
            CustomsChecklist.customs_record_id == rec.id, CustomsChecklist.item_code == item_code
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Checklist item '{item_code}' not found.")

    item.status = payload.status
    item.remarks = payload.remarks
    item.checked_by = actor.user.id
    item.checked_at = datetime.now(UTC)

    record_audit_log(
        db,
        action="CUSTOMS_CHECKLIST_UPDATED",
        entity_type="customs_record",
        entity_id=rec.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"item_code": item_code, "status": payload.status},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/shipments/{shipment_id}/authorize-filing", response_model=CustomsRecordOut)
def authorize_customs_filing(
    shipment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("customs:submit")),
    db: Session = Depends(get_db),
) -> CustomsRecord:
    rec = _get_customs_by_shipment(db, shipment_id)
    required_pre_filing = {"IEC_VERIFIED", "AD_CODE_REGISTERED", "HS_CODE_RESTRICTED_CHECK", "INVOICE_PACKING_CROSSCHECK"}
    items_by_code = {c.item_code: c for c in rec.checklists}

    incomplete = [
        code for code in sorted(required_pre_filing) if code not in items_by_code or items_by_code[code].status != "PASSED"
    ]
    if incomplete or not rec.iec_verified or not rec.restricted_goods_checked:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "CUSTOMS_PREFLIGHT_INCOMPLETE",
                "message": "Cannot authorize customs filing until IEC, restricted goods, and mandatory checks pass.",
                "incomplete_items": incomplete,
            },
        )
    if rec.restricted_goods_status == "PROHIBITED":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Cargo marked PROHIBITED for export.")

    settings = get_settings()
    rec.clearance_status = "READY_FOR_FILING"
    rec.external_channel_status = (
        "ICEGATE_AUTHORIZED_CHANNEL_ACTIVE"
        if settings.icegate_enabled
        else "PENDING_AUTHORIZED_ICEGATE_CREDENTIALS"
    )
    rec.updated_by = actor.user.id

    db.add(
        IntegrationLog(
            provider="ICEGATE",
            direction="OUTBOUND",
            endpoint="shipping-bill/prepare",
            status="AUTHORIZED_FOR_FILING_MANUAL_HANDOFF" if not settings.icegate_enabled else "QUEUED",
            entity_type="customs_record",
            entity_id=str(rec.id),
            raw_payload={"shipping_bill_number": rec.shipping_bill_number, "iec": rec.iec_number},
            error_message=None if settings.icegate_enabled else "ICEGATE direct EDI/DSC credentials not configured; CHA manual portal submission required.",
        )
    )
    record_audit_log(
        db,
        action="CUSTOMS_FILING_AUTHORIZED",
        entity_type="customs_record",
        entity_id=rec.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"clearance_status": rec.clearance_status, "external_channel_status": rec.external_channel_status},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _get_customs_by_shipment(db, shipment_id)
