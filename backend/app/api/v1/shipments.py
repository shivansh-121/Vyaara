"""Bookings, shipments, containers, milestones, and tracking routes."""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import get_db
from app.core.notifications import notify_customer_users
from app.core.rbac import AuthenticatedActor, require_permissions
from app.models.crm import Customer
from app.models.customs import CustomsChecklist, CustomsRecord
from app.models.enquiry import Enquiry
from app.models.governance import IntegrationLog
from app.models.master import Carrier, Company, Port
from app.models.pricing import Quotation
from app.models.shipment import Booking, ConsolidationGroup, Container, Shipment, ShipmentMilestone
from app.schemas.shipment import (
    BookingConfirm,
    BookingCreate,
    BookingOut,
    ConsolidationAssignShipments,
    ConsolidationGroupCreate,
    ConsolidationGroupOut,
    ContainerCreate,
    ContainerOut,
    ContainerUpdate,
    MilestoneCreate,
    MilestoneOut,
    ShipmentOut,
    ShipmentUpdate,
)

router = APIRouter(tags=["Bookings, Shipments & Tracking"])

STANDARD_EXPORT_CUSTOMS_CHECKLIST = [
    ("IEC_VERIFIED", "Exporter DGFT IEC Verified", True),
    ("AD_CODE_REGISTERED", "AD Code Registered at Port of Loading", True),
    ("HS_CODE_RESTRICTED_CHECK", "HS Code Export Policy & Restricted Goods Check", True),
    ("SCOMET_EXPORT_CONTROL", "SCOMET Dual-Use Screening", True),
    ("INVOICE_PACKING_CROSSCHECK", "Commercial Invoice & Packing List Cross-Check", True),
    ("VGM_SUBMITTED", "SOLAS VGM Declaration Verified", True),
    ("E_SANCHIT_IRN_LINKED", "e-SANCHIT Supporting Documents & IRN Linked", False),
    ("SHIPPING_BILL_FILED", "Shipping Bill Filed via Authorized Channel", True),
    ("LEO_ORDER_RECEIVED", "Let Export Order (LEO) Granted by Customs", True),
]


def _create_shipment_for_booking(
    db: Session,
    *,
    booking: Booking,
    quotation: Quotation,
    company: Company,
    vessel_name: str | None,
    voyage_number: str | None,
    etd: datetime | None,
    eta: datetime | None,
) -> Shipment:
    existing = db.scalar(select(Shipment).where(Shipment.booking_id == booking.id))
    if existing is not None:
        return existing

    enquiry = db.get(Enquiry, quotation.enquiry_id)
    customer = db.get(Customer, quotation.customer_id)
    if enquiry is None or customer is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Related enquiry or customer missing for quotation.",
        )

    seq = company.shipment_next_seq
    company.shipment_next_seq += 1
    ref = f"{company.shipment_prefix}{seq:06d}"

    shipment = Shipment(
        shipment_reference=ref,
        booking_id=booking.id,
        customer_id=quotation.customer_id,
        shipper_name=enquiry.shipper_name,
        consignee_name=enquiry.consignee_name,
        origin_city=enquiry.origin_city,
        destination_city=enquiry.destination_city,
        pol_id=quotation.origin_port_id,
        pod_id=quotation.destination_port_id,
        transport_mode=quotation.transport_mode,
        operation_type=enquiry.operation_type,
        shipment_type=quotation.shipment_type,
        incoterm=quotation.incoterm,
        carrier_id=booking.carrier_id,
        vessel_name=vessel_name,
        voyage_number=voyage_number,
        carrier_booking_ref=booking.carrier_booking_ref,
        etd=etd,
        eta=eta,
        status="BOOKED",
        cargo_description=enquiry.cargo_description,
        total_packages=enquiry.package_count,
        total_gross_weight_kg=enquiry.gross_weight_kg,
        total_volume_cbm=enquiry.volume_cbm,
        is_test_data=quotation.is_test_data,
    )
    db.add(shipment)
    db.flush()

    db.add(
        ShipmentMilestone(
            shipment_id=shipment.id,
            milestone_code="BOOKING_CONFIRMED",
            title="Shipment Created from Confirmed Booking",
            location=enquiry.origin_city,
            event_time=datetime.now(UTC),
            is_actual=True,
            source="MANUAL_VERIFIED",
            notes=f"Booking {booking.booking_number}",
            recorded_by=booking.approved_by,
        )
    )

    customs = CustomsRecord(
        shipment_id=shipment.id,
        iec_number=customer.iec_code,
        hs_code=enquiry.hs_code,
        clearance_status="DOCS_PENDING",
        external_channel_status="PENDING_AUTHORIZED_ICEGATE_CREDENTIALS",
    )
    db.add(customs)
    db.flush()
    for code, label, mandatory in STANDARD_EXPORT_CUSTOMS_CHECKLIST:
        db.add(
            CustomsChecklist(
                customs_record_id=customs.id,
                item_code=code,
                item_label=label,
                is_mandatory=mandatory,
                status="PENDING",
            )
        )
    return shipment


@router.get("/bookings", response_model=list[BookingOut])
def list_bookings(
    actor: AuthenticatedActor = Depends(require_permissions("bookings:read")),
    db: Session = Depends(get_db),
) -> list[Booking]:
    stmt = select(Booking).order_by(Booking.created_at.desc())
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Booking.customer_id == actor.user.customer_id)
    return list(db.scalars(stmt).all())


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    actor: AuthenticatedActor = Depends(require_permissions("bookings:write")),
    db: Session = Depends(get_db),
) -> Booking:
    quotation = db.scalar(select(Quotation).where(Quotation.id == payload.quotation_id).with_for_update())
    if quotation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    if quotation.offer_status != "ACCEPTED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Booking requires an ACCEPTED quotation (current: {quotation.offer_status}).",
        )
    if db.scalar(select(Booking).where(Booking.quotation_id == quotation.id)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A booking already exists for this quotation.",
        )

    company = db.scalars(select(Company).with_for_update()).first()
    assert company is not None
    seq = company.booking_next_seq
    company.booking_next_seq += 1
    booking_num = f"{company.booking_prefix}{seq:06d}"

    now = datetime.now(UTC)
    is_confirmed = payload.confirm_immediately and bool(payload.carrier_booking_ref)
    booking = Booking(
        booking_number=booking_num,
        quotation_id=quotation.id,
        quotation_version_no=quotation.current_version,
        customer_id=quotation.customer_id,
        carrier_id=payload.carrier_id,
        carrier_booking_ref=payload.carrier_booking_ref,
        status="CONFIRMED" if is_confirmed else "PENDING_CARRIER",
        approved_by=actor.user.id if is_confirmed else None,
        approved_at=now if is_confirmed else None,
    )
    db.add(booking)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate booking detected.") from exc

    if is_confirmed:
        _create_shipment_for_booking(
            db,
            booking=booking,
            quotation=quotation,
            company=company,
            vessel_name=payload.vessel_name,
            voyage_number=payload.voyage_number,
            etd=payload.etd,
            eta=payload.eta,
        )

    record_audit_log(
        db,
        action="BOOKING_CREATED",
        entity_type="booking",
        entity_id=booking.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"booking_number": booking_num, "status": booking.status},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(booking)
    return booking


@router.post("/bookings/{booking_id}/confirm", response_model=ShipmentOut)
def confirm_booking_and_create_shipment(
    booking_id: uuid.UUID,
    payload: BookingConfirm,
    actor: AuthenticatedActor = Depends(require_permissions("bookings:write")),
    db: Session = Depends(get_db),
) -> Shipment:
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    if booking.status == "CANCELLED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot confirm a cancelled booking.")

    quotation = db.get(Quotation, booking.quotation_id)
    company = db.scalars(select(Company).with_for_update()).first()
    if quotation is None or company is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Related quotation or company settings missing for booking.",
        )

    booking.carrier_id = payload.carrier_id or booking.carrier_id
    booking.carrier_booking_ref = payload.carrier_booking_ref
    booking.status = "CONFIRMED"
    booking.approved_by = actor.user.id
    booking.approved_at = datetime.now(UTC)

    shipment = _create_shipment_for_booking(
        db,
        booking=booking,
        quotation=quotation,
        company=company,
        vessel_name=payload.vessel_name,
        voyage_number=payload.voyage_number,
        etd=payload.etd,
        eta=payload.eta,
    )
    notify_customer_users(
        db,
        customer_id=shipment.customer_id,
        title=f"Booking Confirmed: {shipment.shipment_reference}",
        body=f"Carrier Ref: {booking.carrier_booking_ref or 'Assigned'} | Vessel: {shipment.vessel_name or 'TBA'}",
        entity_type="shipment",
        entity_id=shipment.id,
    )
    record_audit_log(
        db,
        action="BOOKING_CONFIRMED_SHIPMENT_CREATED",
        entity_type="shipment",
        entity_id=shipment.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={
            "booking_number": booking.booking_number,
            "shipment_reference": shipment.shipment_reference,
            "carrier_booking_ref": booking.carrier_booking_ref,
        },
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_shipment(db, shipment.id)


def _load_shipment(db: Session, shipment_id: uuid.UUID) -> Shipment:
    shipment = db.scalar(
        select(Shipment)
        .options(selectinload(Shipment.containers), selectinload(Shipment.milestones))
        .where(Shipment.id == shipment_id)
    )
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    return shipment


@router.get("/shipments", response_model=list[ShipmentOut])
def list_shipments(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permissions("shipments:read")),
    db: Session = Depends(get_db),
) -> list[Shipment]:
    stmt = (
        select(Shipment)
        .options(selectinload(Shipment.containers), selectinload(Shipment.milestones))
        .order_by(Shipment.created_at.desc())
    )
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Shipment.customer_id == actor.user.customer_id)
    if status_filter:
        stmt = stmt.where(Shipment.status == status_filter.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Shipment.shipment_reference.ilike(pattern),
                Shipment.vessel_name.ilike(pattern),
                Shipment.carrier_booking_ref.ilike(pattern),
                Shipment.cargo_description.ilike(pattern),
            )
        )
    return list(db.scalars(stmt.offset(offset).limit(limit)).all())


@router.get("/shipments/{shipment_id}", response_model=ShipmentOut)
def get_shipment(
    shipment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:read")),
    db: Session = Depends(get_db),
) -> Shipment:
    shipment = _load_shipment(db, shipment_id)
    actor.ensure_customer_access(shipment.customer_id)
    return shipment


@router.patch("/shipments/{shipment_id}", response_model=ShipmentOut)
def update_shipment(
    shipment_id: uuid.UUID,
    payload: ShipmentUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> Shipment:
    shipment = _load_shipment(db, shipment_id)
    before = {"vessel_name": shipment.vessel_name, "voyage_number": shipment.voyage_number, "status": shipment.status}
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(shipment, k, v)
    record_audit_log(
        db,
        action="SHIPMENT_UPDATED",
        entity_type="shipment",
        entity_id=shipment.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state=before,
        after_state={"vessel_name": shipment.vessel_name, "voyage_number": shipment.voyage_number, "status": shipment.status},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_shipment(db, shipment.id)


@router.post("/shipments/{shipment_id}/containers", response_model=ContainerOut, status_code=status.HTTP_201_CREATED)
def add_container(
    shipment_id: uuid.UUID,
    payload: ContainerCreate,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> Container:
    shipment = _load_shipment(db, shipment_id)
    number = payload.container_number.strip().upper()
    if any(c.container_number == number for c in shipment.containers):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Container {number} already assigned.")

    cont = Container(
        shipment_id=shipment.id,
        container_number=number,
        container_type=payload.container_type,
        seal_number=payload.seal_number,
        tare_weight_kg=payload.tare_weight_kg,
        vgm_weight_kg=payload.vgm_weight_kg,
        packages_count=payload.packages_count,
        gross_weight_kg=payload.gross_weight_kg,
        volume_cbm=payload.volume_cbm,
        free_days_pol=payload.free_days_pol,
        free_days_pod=payload.free_days_pod,
        gate_out_empty_at=payload.gate_out_empty_at,
        gate_in_pol_at=payload.gate_in_pol_at,
        discharged_pod_at=payload.discharged_pod_at,
        empty_returned_at=payload.empty_returned_at,
    )
    db.add(cont)
    db.flush()

    # Recompute shipment totals if container quantities are entered
    all_conts = list(db.scalars(select(Container).where(Container.shipment_id == shipment.id)).all())
    sum_pkgs = sum(c.packages_count for c in all_conts)
    sum_wt = sum((Decimal(c.gross_weight_kg) for c in all_conts), Decimal("0.0000"))
    if sum_pkgs > 0:
        shipment.total_packages = sum_pkgs
    if sum_wt > 0:
        shipment.total_gross_weight_kg = sum_wt

    record_audit_log(
        db,
        action="CONTAINER_ADDED",
        entity_type="shipment",
        entity_id=shipment.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"container_number": number, "seal_number": payload.seal_number},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(cont)
    return cont


@router.patch("/shipments/{shipment_id}/containers/{container_id}", response_model=ContainerOut)
def update_container_detention(
    shipment_id: uuid.UUID,
    container_id: uuid.UUID,
    payload: ContainerUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> Container:
    cont = db.scalar(
        select(Container).where(Container.id == container_id, Container.shipment_id == shipment_id)
    )
    if cont is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Container not found.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cont, k, v)

    record_audit_log(
        db,
        action="CONTAINER_DETENTION_UPDATED",
        entity_type="shipment",
        entity_id=shipment_id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={
            "container_number": cont.container_number,
            "free_days_pol": cont.free_days_pol,
            "free_days_pod": cont.free_days_pod,
        },
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(cont)
    return cont


@router.post("/shipments/{shipment_id}/milestones", response_model=MilestoneOut, status_code=status.HTTP_201_CREATED)
def add_milestone(
    shipment_id: uuid.UUID,
    payload: MilestoneCreate,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> ShipmentMilestone:
    shipment = _load_shipment(db, shipment_id)
    ms = ShipmentMilestone(
        shipment_id=shipment.id,
        milestone_code=payload.milestone_code,
        title=payload.title.strip(),
        location=payload.location.strip(),
        event_time=payload.event_time,
        is_actual=payload.is_actual,
        source="MANUAL_VERIFIED",
        notes=payload.notes,
        recorded_by=actor.user.id,
    )
    db.add(ms)

    status_map = {
        "FACTORY_STUFFING": "STUFFING",
        "GATE_IN_POL": "GATE_IN",
        "CUSTOMS_CLEARED_LEO": "CUSTOMS_CLEARED",
        "VESSEL_LOADED": "LOADED_ON_VESSEL",
        "VESSEL_DEPARTED": "IN_TRANSIT",
        "VESSEL_ARRIVED_POD": "ARRIVED_POD",
        "DISCHARGED": "DISCHARGED",
        "DELIVERED": "DELIVERED",
    }
    if payload.is_actual and payload.milestone_code in status_map:
        shipment.status = status_map[payload.milestone_code]
    if payload.is_actual and payload.milestone_code == "VESSEL_DEPARTED":
        shipment.atd = payload.event_time
    if payload.is_actual and payload.milestone_code == "VESSEL_ARRIVED_POD":
        shipment.ata = payload.event_time

    notify_customer_users(
        db,
        customer_id=shipment.customer_id,
        title=f"Shipment Update ({shipment.shipment_reference}): {ms.title}",
        body=f"{ms.location} — Status: {shipment.status}",
        entity_type="shipment",
        entity_id=shipment.id,
    )
    record_audit_log(
        db,
        action="SHIPMENT_MILESTONE_RECORDED",
        entity_type="shipment",
        entity_id=shipment.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"milestone": payload.milestone_code, "is_actual": payload.is_actual, "location": payload.location},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(ms)
    return ms


@router.get("/shipments/{shipment_id}/tracking")
def get_shipment_tracking(
    shipment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:read")),
    db: Session = Depends(get_db),
) -> dict:
    shipment = _load_shipment(db, shipment_id)
    actor.ensure_customer_access(shipment.customer_id)
    settings = get_settings()
    carrier = db.get(Carrier, shipment.carrier_id) if shipment.carrier_id else None
    customs = db.scalar(select(CustomsRecord).where(CustomsRecord.shipment_id == shipment.id))

    carrier_sync_state = (
        "ACTIVE_INTEGRATION"
        if settings.carrier_api_enabled
        else "PENDING_AUTHORIZED_CARRIER_API_CREDENTIALS"
    )
    if not settings.carrier_api_enabled:
        db.add(
            IntegrationLog(
                provider=carrier.name if carrier else "CARRIER_API",
                direction="OUTBOUND",
                endpoint="tracking/containers",
                status="PENDING_AUTHORIZED_CREDENTIALS",
                entity_type="shipment",
                entity_id=str(shipment.id),
                error_message="Live carrier API disabled; returning only verified persisted milestones.",
            )
        )
        db.commit()

    now_dt = datetime.now(UTC)
    detention_rows = []
    for c in shipment.containers:
        pol_days = None
        if c.gate_out_empty_at is not None:
            gout = c.gate_out_empty_at if c.gate_out_empty_at.tzinfo else c.gate_out_empty_at.replace(tzinfo=UTC)
            end = (c.gate_in_pol_at if c.gate_in_pol_at.tzinfo else c.gate_in_pol_at.replace(tzinfo=UTC)) if c.gate_in_pol_at else now_dt
            pol_days = max(0, (end - gout).days)
        pod_days = None
        if c.discharged_pod_at is not None:
            dis = c.discharged_pod_at if c.discharged_pod_at.tzinfo else c.discharged_pod_at.replace(tzinfo=UTC)
            end = (c.empty_returned_at if c.empty_returned_at.tzinfo else c.empty_returned_at.replace(tzinfo=UTC)) if c.empty_returned_at else now_dt
            pod_days = max(0, (end - dis).days)
        detention_rows.append(
            {
                "container_number": c.container_number,
                "free_days_pol": c.free_days_pol,
                "elapsed_pol_days": pol_days,
                "pol_over_free_days": bool(pol_days is not None and pol_days > c.free_days_pol),
                "free_days_pod": c.free_days_pod,
                "elapsed_pod_days": pod_days,
                "pod_over_free_days": bool(pod_days is not None and pod_days > c.free_days_pod),
            }
        )

    return {
        "shipment_reference": shipment.shipment_reference,
        "status": shipment.status,
        "carrier_name": carrier.name if carrier else None,
        "vessel_name": shipment.vessel_name,
        "voyage_number": shipment.voyage_number,
        "etd": shipment.etd,
        "atd": shipment.atd,
        "eta": shipment.eta,
        "ata": shipment.ata,
        "customs_clearance_status": customs.clearance_status if customs else None,
        "carrier_api_state": carrier_sync_state,
        "containers": [
            {
                "container_number": c.container_number,
                "type": c.container_type,
                "seal_number": c.seal_number,
                "free_days_pol": c.free_days_pol,
                "free_days_pod": c.free_days_pod,
            }
            for c in shipment.containers
        ],
        "container_detention": detention_rows,
        "milestones": [
            {
                "milestone_code": m.milestone_code,
                "title": m.title,
                "location": m.location,
                "event_time": m.event_time,
                "is_actual": m.is_actual,
                "source": m.source,
                "notes": m.notes,
            }
            for m in shipment.milestones
        ],
    }


@router.get("/consolidations", response_model=list[ConsolidationGroupOut])
def list_consolidation_groups(
    actor: AuthenticatedActor = Depends(require_permissions("shipments:read")),
    db: Session = Depends(get_db),
) -> list[ConsolidationGroup]:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="LCL consoles are restricted to staff.")
    return list(db.scalars(select(ConsolidationGroup).order_by(ConsolidationGroup.created_at.desc())).all())


@router.post("/consolidations", response_model=ConsolidationGroupOut, status_code=status.HTTP_201_CREATED)
def create_consolidation_group(
    payload: ConsolidationGroupCreate,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> ConsolidationGroup:
    if db.get(Port, payload.pol_id) is None or db.get(Port, payload.pod_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="POL or POD port not found.")

    ref = f"CONS-{uuid.uuid4().hex[:8].upper()}"
    grp = ConsolidationGroup(
        consolidation_ref=ref,
        mbl_number=payload.mbl_number,
        carrier_id=payload.carrier_id,
        pol_id=payload.pol_id,
        pod_id=payload.pod_id,
        container_number=payload.container_number.strip().upper() if payload.container_number else None,
        container_type=payload.container_type,
        vessel_name=payload.vessel_name,
        voyage_number=payload.voyage_number,
        etd=payload.etd,
        eta=payload.eta,
        total_master_cost_inr=payload.total_master_cost_inr.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        status="PLANNING",
        notes=payload.notes,
        created_by=actor.user.id,
    )
    db.add(grp)
    db.flush()
    record_audit_log(
        db,
        action="LCL_CONSOLIDATION_CREATED",
        entity_type="consolidation_group",
        entity_id=grp.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"consolidation_ref": ref, "total_master_cost_inr": grp.total_master_cost_inr},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(grp)
    return grp


@router.get("/consolidations/{group_id}")
def get_consolidation_details(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:read")),
    db: Session = Depends(get_db),
) -> dict:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="LCL consoles are restricted to staff.")
    grp = db.get(ConsolidationGroup, group_id)
    if grp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consolidation group not found.")

    members = list(db.scalars(select(Shipment).where(Shipment.consolidation_group_id == grp.id)).all())
    total_cbm = sum((Decimal(s.total_volume_cbm or 0) for s in members), Decimal("0.0000"))
    total_wt = sum((Decimal(s.total_gross_weight_kg) for s in members), Decimal("0.0000"))
    basis = "CBM" if total_cbm > 0 else "GROSS_WEIGHT"
    denom = total_cbm if total_cbm > 0 else total_wt

    allocations = []
    allocated_running = Decimal("0.00")
    for idx, s in enumerate(members):
        metric = Decimal(s.total_volume_cbm or 0) if basis == "CBM" else Decimal(s.total_gross_weight_kg)
        if denom > 0:
            if idx == len(members) - 1:
                share = (Decimal(grp.total_master_cost_inr) - allocated_running).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                share = (Decimal(grp.total_master_cost_inr) * metric / denom).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                allocated_running += share
        else:
            share = Decimal("0.00")
        allocations.append(
            {
                "shipment_id": str(s.id),
                "shipment_reference": s.shipment_reference,
                "shipment_type": s.shipment_type,
                "volume_cbm": str(s.total_volume_cbm or Decimal("0.0000")),
                "gross_weight_kg": str(s.total_gross_weight_kg),
                "allocated_master_cost_inr": str(share),
            }
        )

    return {
        "group": ConsolidationGroupOut.model_validate(grp),
        "allocation_basis": basis,
        "shipments": allocations,
    }


@router.post("/consolidations/{group_id}/assign-shipments")
def assign_shipments_to_consolidation(
    group_id: uuid.UUID,
    payload: ConsolidationAssignShipments,
    actor: AuthenticatedActor = Depends(require_permissions("shipments:write")),
    db: Session = Depends(get_db),
) -> dict:
    grp = db.get(ConsolidationGroup, group_id)
    if grp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consolidation group not found.")

    assigned_refs = []
    for sid in payload.shipment_ids:
        shp = db.get(Shipment, sid)
        if shp is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Shipment {sid} not found.")
        shp.consolidation_group_id = grp.id
        assigned_refs.append(shp.shipment_reference)

    if assigned_refs and grp.status == "PLANNING":
        grp.status = "STUFFED"

    record_audit_log(
        db,
        action="LCL_SHIPMENTS_CONSOLIDATED",
        entity_type="consolidation_group",
        entity_id=grp.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"assigned_shipments": assigned_refs},
        ip_address=actor.ip_address,
    )
    db.commit()
    return {"consolidation_ref": grp.consolidation_ref, "assigned_shipments": assigned_refs}
