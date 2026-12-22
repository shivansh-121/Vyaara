"""Rate cards and commercial quotation API endpoints."""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.notifications import notify_customer_users, notify_roles
from app.core.rbac import AuthenticatedActor, require_permissions
from app.models.crm import Customer
from app.models.master import Company, Port
from app.models.pricing import Quotation, RateCard, RateComponent
from app.schemas.pricing import (
    QuotationCustomerDecision,
    QuotationGenerateRequest,
    QuotationOut,
    QuotationRevisionRequest,
    RateCardCreate,
    RateCardOut,
)
from app.services.pdf_service import generate_quotation_pdf
from app.services.pricing_engine import PricingEngine

router = APIRouter(tags=["Rate Management & Quotations"])


@router.get("/rates", response_model=list[RateCardOut])
def list_rate_cards(
    origin_port_id: uuid.UUID | None = Query(default=None),
    destination_port_id: uuid.UUID | None = Query(default=None),
    active_only: bool = Query(default=True),
    _actor: AuthenticatedActor = Depends(require_permissions("rates:read")),
    db: Session = Depends(get_db),
) -> list[RateCard]:
    stmt = select(RateCard).options(selectinload(RateCard.components)).order_by(RateCard.created_at.desc())
    if active_only:
        stmt = stmt.where(RateCard.is_active.is_(True))
    if origin_port_id:
        stmt = stmt.where(RateCard.origin_port_id == origin_port_id)
    if destination_port_id:
        stmt = stmt.where(RateCard.destination_port_id == destination_port_id)
    return list(db.scalars(stmt).all())


@router.post("/rates", response_model=RateCardOut, status_code=status.HTTP_201_CREATED)
def create_rate_card(
    payload: RateCardCreate,
    actor: AuthenticatedActor = Depends(require_permissions("rates:write")),
    db: Session = Depends(get_db),
) -> RateCard:
    code = payload.rate_code.strip().upper()
    if db.scalar(select(RateCard).where(RateCard.rate_code == code)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Rate card '{code}' already exists.")

    card = RateCard(
        rate_code=code,
        source_type=payload.source_type,
        source_name=payload.source_name.strip(),
        carrier_id=payload.carrier_id,
        vendor_id=payload.vendor_id,
        customer_id=payload.customer_id,
        origin_port_id=payload.origin_port_id,
        destination_port_id=payload.destination_port_id,
        transport_mode=payload.transport_mode,
        shipment_type=payload.shipment_type,
        container_type=payload.container_type,
        currency_code=payload.currency_code.upper(),
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
        conditions=payload.conditions,
        is_test_data=payload.is_test_data,
        created_by=actor.user.id,
    )
    db.add(card)
    db.flush()

    for comp in payload.components:
        db.add(
            RateComponent(
                rate_card_id=card.id,
                charge_code=comp.charge_code.strip().upper(),
                charge_name=comp.charge_name.strip(),
                category=comp.category,
                calc_basis=comp.calc_basis,
                unit_rate=comp.unit_rate,
                min_amount=comp.min_amount,
                currency_code=comp.currency_code.upper(),
                tax_rate_percent=comp.tax_rate_percent,
                is_estimated=comp.is_estimated,
                applicable_incoterms=comp.applicable_incoterms,
                mandatory_for_incoterms=comp.mandatory_for_incoterms,
                notes=comp.notes,
            )
        )

    record_audit_log(
        db,
        action="RATE_CARD_CREATED",
        entity_type="rate_card",
        entity_id=card.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"rate_code": code, "source_name": card.source_name, "valid_to": card.valid_to},
        ip_address=actor.ip_address,
    )
    db.commit()
    return db.scalar(select(RateCard).options(selectinload(RateCard.components)).where(RateCard.id == card.id))


def _load_quotation(db: Session, quotation_id: uuid.UUID) -> Quotation:
    q = db.scalar(
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.versions))
        .where(Quotation.id == quotation_id)
    )
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    return q


def _serialize_quotation_for_actor(q: Quotation, actor: AuthenticatedActor) -> QuotationOut:
    out = QuotationOut.model_validate(q)
    if actor.is_customer:
        out.markup_amount = None
        for item in out.items:
            item.cost_amount = None
            item.markup_amount = None
    return out


@router.get("/quotations", response_model=list[QuotationOut])
def list_quotations(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permissions("quotations:read")),
    db: Session = Depends(get_db),
) -> list[QuotationOut]:
    stmt = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.versions))
        .order_by(Quotation.created_at.desc())
    )
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(
            Quotation.customer_id == actor.user.customer_id,
            Quotation.offer_status.in_(["SENT", "ACCEPTED", "REJECTED", "EXPIRED"]),
        )
    if status_filter:
        stmt = stmt.where(Quotation.offer_status == status_filter.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Quotation.quotation_number.ilike(pattern),
                Quotation.incoterm.ilike(pattern),
            )
        )
    return [_serialize_quotation_for_actor(qt, actor) for qt in db.scalars(stmt.offset(offset).limit(limit)).all()]


@router.get("/quotations/{quotation_id}", response_model=QuotationOut)
def get_quotation(
    quotation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:read")),
    db: Session = Depends(get_db),
) -> QuotationOut:
    q = _load_quotation(db, quotation_id)
    actor.ensure_customer_access(q.customer_id)
    if actor.is_customer and q.offer_status not in {"SENT", "ACCEPTED", "REJECTED", "EXPIRED"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Quotation is not yet released to customer.")
    return _serialize_quotation_for_actor(q, actor)


@router.post("/quotations/calculate", response_model=QuotationOut, status_code=status.HTTP_201_CREATED)
def calculate_and_create_quotation(
    payload: QuotationGenerateRequest,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:write")),
    db: Session = Depends(get_db),
) -> Quotation:
    quotation = PricingEngine.generate_quotation(
        db,
        enquiry_id=payload.enquiry_id,
        origin_port_id=payload.origin_port_id,
        destination_port_id=payload.destination_port_id,
        quote_currency=payload.quote_currency,
        markup_percent=payload.markup_percent,
        pricing_date=payload.pricing_date or date.today(),
        valid_until=payload.valid_until,
        actor_user_id=actor.user.id,
        rate_card_ids=payload.rate_card_ids,
        payment_terms=payload.payment_terms,
        excluded_services=payload.excluded_services,
        conditions=payload.conditions,
        allow_incomplete_draft=payload.allow_incomplete_draft,
    )
    record_audit_log(
        db,
        action="QUOTATION_CALCULATED",
        entity_type="quotation",
        entity_id=quotation.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={
            "quotation_number": quotation.quotation_number,
            "grand_total": quotation.grand_total,
            "completeness_status": quotation.completeness_status,
            "offer_status": quotation.offer_status,
            "is_confirmed_offer": quotation.is_confirmed_offer,
        },
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, quotation.id)


@router.post("/quotations/{quotation_id}/recalculate", response_model=QuotationOut)
def recalculate_quotation(
    quotation_id: uuid.UUID,
    payload: QuotationGenerateRequest,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:write")),
    db: Session = Depends(get_db),
) -> Quotation:
    quotation = PricingEngine.generate_quotation(
        db,
        enquiry_id=payload.enquiry_id,
        origin_port_id=payload.origin_port_id,
        destination_port_id=payload.destination_port_id,
        quote_currency=payload.quote_currency,
        markup_percent=payload.markup_percent,
        pricing_date=payload.pricing_date or date.today(),
        valid_until=payload.valid_until,
        actor_user_id=actor.user.id,
        rate_card_ids=payload.rate_card_ids,
        payment_terms=payload.payment_terms,
        excluded_services=payload.excluded_services,
        conditions=payload.conditions,
        allow_incomplete_draft=payload.allow_incomplete_draft,
        existing_quotation_id=quotation_id,
    )
    record_audit_log(
        db,
        action="QUOTATION_RECALCULATED",
        entity_type="quotation",
        entity_id=quotation.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"version_no": quotation.current_version, "grand_total": quotation.grand_total},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, quotation.id)


@router.post("/quotations/{quotation_id}/approve", response_model=QuotationOut)
def approve_quotation(
    quotation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:approve")),
    db: Session = Depends(get_db),
) -> Quotation:
    q = _load_quotation(db, quotation_id)
    if q.completeness_status == "MISSING_COMPONENTS":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot approve a quotation with missing rate components.",
        )
    if q.offer_status not in {"PENDING_APPROVAL", "DRAFT"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot approve quote in status {q.offer_status}.")
    q.offer_status = "APPROVED_INTERNAL"
    q.is_confirmed_offer = q.completeness_status == "COMPLETE_VERIFIED"
    record_audit_log(
        db,
        action="QUOTATION_APPROVED_INTERNAL",
        entity_type="quotation",
        entity_id=q.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"offer_status": q.offer_status, "is_confirmed_offer": q.is_confirmed_offer},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, q.id)


@router.post("/quotations/{quotation_id}/send", response_model=QuotationOut)
def send_quotation_to_customer(
    quotation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:write")),
    db: Session = Depends(get_db),
) -> Quotation:
    q = _load_quotation(db, quotation_id)
    if q.completeness_status == "MISSING_COMPONENTS":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot send an incomplete quotation with missing rate components.",
        )
    if q.offer_status not in {"APPROVED_INTERNAL"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Quotation must be APPROVED_INTERNAL before sending (current: {q.offer_status}).",
        )
    if q.valid_until < date.today():
        q.offer_status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Quotation is expired.")
    q.offer_status = "SENT"
    notify_customer_users(
        db,
        customer_id=q.customer_id,
        title=f"Quotation Ready: {q.quotation_number}",
        body=f"Total: {q.grand_total} {q.currency_code} ({q.incoterm}), valid until {q.valid_until}.",
        entity_type="quotation",
        entity_id=q.id,
    )
    record_audit_log(
        db,
        action="QUOTATION_SENT",
        entity_type="quotation",
        entity_id=q.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"offer_status": "SENT", "is_confirmed_offer": q.is_confirmed_offer},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, q.id)


@router.post("/quotations/{quotation_id}/decision", response_model=QuotationOut)
def decide_quotation(
    quotation_id: uuid.UUID,
    payload: QuotationCustomerDecision,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:accept")),
    db: Session = Depends(get_db),
) -> Quotation:
    q = _load_quotation(db, quotation_id)
    actor.ensure_customer_access(q.customer_id)

    if q.offer_status != "SENT":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Quotation must be in SENT state to record customer decision (current: {q.offer_status}).",
        )
    if q.valid_until < date.today():
        q.offer_status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Quotation has expired.")
    if payload.decision == "ACCEPTED" and q.completeness_status == "MISSING_COMPONENTS":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot accept quotation with missing rate components.",
        )

    q.offer_status = payload.decision
    if payload.decision == "ACCEPTED":
        q.accepted_by = actor.user.id
        q.accepted_at = datetime.now(UTC)

    notify_roles(
        db,
        role_codes=["SALES_EXEC", "OPERATIONS_MANAGER"],
        title=f"Quotation {payload.decision}: {q.quotation_number}",
        body=f"Customer marked quotation {q.quotation_number} as {payload.decision}.",
        entity_type="quotation",
        entity_id=q.id,
    )
    record_audit_log(
        db,
        action=f"QUOTATION_{payload.decision}",
        entity_type="quotation",
        entity_id=q.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"offer_status": q.offer_status, "notes": payload.notes},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, q.id)


@router.post("/quotations/{quotation_id}/request-revision", response_model=QuotationOut)
def request_quotation_revision(
    quotation_id: uuid.UUID,
    payload: QuotationRevisionRequest,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:accept")),
    db: Session = Depends(get_db),
) -> Quotation:
    q = _load_quotation(db, quotation_id)
    actor.ensure_customer_access(q.customer_id)
    if q.offer_status in {"ACCEPTED", "EXPIRED", "CANCELLED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot request revision when quotation is {q.offer_status}.",
        )
    notify_roles(
        db,
        role_codes=["SALES_EXEC", "OPERATIONS_MANAGER"],
        title=f"Revision Requested: {q.quotation_number}",
        body=f"Customer requested changes: {payload.reason}",
        entity_type="quotation",
        entity_id=q.id,
    )
    record_audit_log(
        db,
        action="QUOTATION_REVISION_REQUESTED",
        entity_type="quotation",
        entity_id=q.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"reason": payload.reason},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_quotation(db, q.id)


@router.get("/quotations/{quotation_id}/pdf")
def download_quotation_pdf(
    quotation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:read")),
    db: Session = Depends(get_db),
):
    q = _load_quotation(db, quotation_id)
    actor.ensure_customer_access(q.customer_id)
    if actor.is_customer and q.offer_status not in {"SENT", "ACCEPTED", "REJECTED", "EXPIRED"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Quotation PDF is not released to customer.")
    company = db.scalars(select(Company)).first()
    customer = db.get(Customer, q.customer_id)
    origin_port = db.get(Port, q.origin_port_id)
    dest_port = db.get(Port, q.destination_port_id)
    if not company or not customer or not origin_port or not dest_port:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related quotation entities missing.")

    pdf_bytes = generate_quotation_pdf(
        quotation=q,
        company=company,
        customer=customer,
        origin_port=origin_port,
        dest_port=dest_port,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{q.quotation_number}_v{q.current_version}.pdf"'},
    )


from decimal import Decimal  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from app.services.pricing_engine import resolve_fx_rate  # noqa: E402


class InstantEstimateRequest(BaseModel):
    origin_port_id: uuid.UUID
    destination_port_id: uuid.UUID
    shipment_type: str = Field(default="FCL", pattern="^(FCL|LCL)$")
    container_type: str | None = Field(default="20GP")
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)


class EstimateLineItem(BaseModel):
    label: str
    amount: Decimal
    currency_code: str


class InstantEstimateOut(BaseModel):
    currency_code: str
    estimated_total: Decimal
    charge_count: int
    breakdown: list[EstimateLineItem] = []
    sources: list[str] = []
    note: str


@router.post("/quotations/estimate", response_model=InstantEstimateOut)
def instant_estimate(
    payload: InstantEstimateRequest,
    _actor: AuthenticatedActor = Depends(require_permissions("enquiries:read")),
    db: Session = Depends(get_db),
) -> InstantEstimateOut:
    """Return a non-binding rough freight estimate without exposing vendor buy rates or markup."""
    today = date.today()
    stmt = (
        select(RateCard)
        .options(selectinload(RateCard.components))
        .where(
            RateCard.is_active.is_(True),
            RateCard.origin_port_id == payload.origin_port_id,
            RateCard.destination_port_id == payload.destination_port_id,
            RateCard.shipment_type == payload.shipment_type,
            RateCard.valid_from <= today,
            RateCard.valid_to >= today,
        )
    )
    if payload.shipment_type == "FCL" and payload.container_type:
        stmt = stmt.where(
            or_(RateCard.container_type == payload.container_type, RateCard.container_type.is_(None))
        )
    card = db.scalar(stmt.order_by(RateCard.created_at.desc()))
    lcl_from_fcl = False
    container_multiplier = Decimal("1")
    derived_note: str | None = None
    if card is None:
        # Fallback to any active rate card on the same POL -> POD lane and scale proportionally
        lane_stmt = (
            select(RateCard)
            .options(selectinload(RateCard.components))
            .where(
                RateCard.is_active.is_(True),
                RateCard.origin_port_id == payload.origin_port_id,
                RateCard.destination_port_id == payload.destination_port_id,
                RateCard.shipment_type == "FCL",
                RateCard.valid_from <= today,
                RateCard.valid_to >= today,
            )
        )
        card = db.scalar(lane_stmt.order_by(RateCard.created_at.desc()))
        if card is not None:
            if payload.shipment_type == "LCL":
                lcl_from_fcl = True
                derived_note = "LCL derived proportionally from FCL 20GP tariff (28 CBM capacity baseline)"
            elif payload.container_type and payload.container_type != card.container_type:
                multipliers = {
                    "20GP": Decimal("1.00"),
                    "40GP": Decimal("1.80"),
                    "40HC": Decimal("1.95"),
                    "20RF": Decimal("2.20"),
                    "40RF": Decimal("3.10"),
                }
                container_multiplier = multipliers.get(payload.container_type.upper(), Decimal("1.00"))
                derived_note = f"{payload.container_type.upper()} scaled from {card.container_type or '20GP'} tariff (×{container_multiplier})"
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active published rate found for this route. Submit an enquiry for a custom quote.",
        )

    target_ccy = payload.currency_code.upper()
    total = Decimal("0.00")
    count = 0
    breakdown: list[EstimateLineItem] = []
    used_fx = False
    for comp in card.components:
        rate_ccy = (comp.currency_code or card.currency_code or "USD").upper()
        if rate_ccy != target_ccy:
            used_fx = True
        fx = resolve_fx_rate(
            db,
            from_currency=rate_ccy,
            to_currency=target_ccy,
            as_of=today,
            rounding_mode="ROUND_HALF_UP",
        )
        if fx is None:
            continue
        basis = (comp.calc_basis or "").upper()
        if lcl_from_fcl:
            billable_cbm = max(payload.quantity, Decimal("1"))
            qty = (billable_cbm / Decimal("28")) if ("CONTAINER" in basis or "CBM" in basis or "WEIGHT" in basis) else Decimal("1")
        else:
            base_qty = payload.quantity if ("CONTAINER" in basis or "CBM" in basis or "WEIGHT" in basis) else Decimal("1")
            qty = base_qty * container_multiplier if ("CONTAINER" in basis) else base_qty
        amount = Decimal(comp.unit_rate) * qty
        if comp.min_amount is not None and amount < Decimal(comp.min_amount):
            amount = Decimal(comp.min_amount)
        tax_mult = Decimal("1") + (Decimal(comp.tax_rate_percent or 0) / Decimal("100"))
        line_total = (amount * fx * tax_mult * Decimal("1.10")).quantize(Decimal("0.01"))
        total += (amount * fx * tax_mult)
        breakdown.append(EstimateLineItem(label=comp.charge_name, amount=line_total, currency_code=target_ccy))
        count += 1

    if count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unable to convert rate currency at this time. Please submit an enquiry instead.",
        )

    # Apply standard estimated commercial buffer without revealing internal cost structure
    estimated = (total * Decimal("1.10")).quantize(Decimal("0.01"))
    sources = [f"Published lane tariff valid through {card.valid_to.isoformat()}"]
    if derived_note:
        sources.append(derived_note)
    if used_fx:
        sources.append("Live market FX rates via open.er-api.com (refreshed every 5 min)")
    return InstantEstimateOut(
        currency_code=target_ccy,
        estimated_total=estimated,
        charge_count=count,
        breakdown=breakdown,
        sources=sources,
        note="Tentative AI estimate only — not a binding offer. Never finalize business solely on this figure; submit an enquiry for a verified quotation.",
    )
