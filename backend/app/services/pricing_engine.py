"""Deterministic Python Decimal Freight Pricing Engine.

Rules enforced:
- All arithmetic executes strictly via decimal.Decimal (never float, never LLM).
- Every rate has source attribution, currency, and effective validity check.
- Missing mandatory rate components or missing/expired FX rates prevent confirmed commercial offers.
- Calculation snapshots are persisted per quotation version for full financial traceability.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ConflictError, DomainError, NotFoundError
from app.models.enquiry import Enquiry
from app.models.governance import ApprovalRequest
from app.models.master import Company, Currency, ExchangeRate, Port
from app.models.pricing import (
    Quotation,
    QuotationItem,
    QuotationVersion,
    RateCard,
    RateComponent,
)

ENGINE_VERSION = "VYAARA-PRICING-1.0.0"

ROUNDING_MAP = {
    "ROUND_HALF_UP": ROUND_HALF_UP,
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
    "ROUND_UP": ROUND_UP,
    "ROUND_DOWN": ROUND_DOWN,
}

# Mandatory charge categories required before a commercial quotation can be marked COMPLETE_VERIFIED.
MANDATORY_CATEGORIES_BY_INCOTERM: dict[str, set[str]] = {
    "EXW": {"INLAND", "ORIGIN", "DOCUMENTATION", "CUSTOMS"},
    "FCA": {"ORIGIN", "DOCUMENTATION", "CUSTOMS"},
    "FOB": {"ORIGIN", "DOCUMENTATION", "CUSTOMS"},
    "CFR": {"FREIGHT", "ORIGIN", "DOCUMENTATION", "CUSTOMS"},
    "CIF": {"FREIGHT", "ORIGIN", "DOCUMENTATION", "CUSTOMS"},
    "DAP": {"FREIGHT", "ORIGIN", "DOCUMENTATION", "CUSTOMS", "DESTINATION"},
    "DDP": {"FREIGHT", "ORIGIN", "DOCUMENTATION", "CUSTOMS", "DESTINATION"},
}


@dataclass(frozen=True)
class CalculatedLine:
    rate_component_id: uuid.UUID
    charge_code: str
    description: str
    category: str
    inclusion_status: str
    source_reference: str
    source_currency: str
    quantity: Decimal
    unit_rate: Decimal
    fx_rate: Decimal
    cost_amount: Decimal
    markup_amount: Decimal
    sell_amount: Decimal
    tax_rate_percent: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    rate_valid_until: date


def quantize_money(value: Decimal, minor_units: int, rounding_mode: str) -> Decimal:
    step = Decimal("1").scaleb(-minor_units)
    return value.quantize(step, rounding=ROUNDING_MAP.get(rounding_mode, ROUND_HALF_UP))


def resolve_fx_rate(
    db: Session,
    *,
    from_currency: str,
    to_currency: str,
    as_of: date,
    rounding_mode: str,
) -> Decimal | None:
    if from_currency == to_currency:
        return Decimal("1.000000")

    direct = db.scalar(
        select(ExchangeRate)
        .where(
            ExchangeRate.base_currency == from_currency,
            ExchangeRate.quote_currency == to_currency,
            ExchangeRate.is_active.is_(True),
            ExchangeRate.valid_from <= as_of,
            ExchangeRate.valid_to >= as_of,
        )
        .order_by(ExchangeRate.created_at.desc())
    )
    if direct is not None:
        return Decimal(direct.rate).quantize(Decimal("0.000001"), rounding=ROUNDING_MAP.get(rounding_mode, ROUND_HALF_UP))

    inverse = db.scalar(
        select(ExchangeRate)
        .where(
            ExchangeRate.base_currency == to_currency,
            ExchangeRate.quote_currency == from_currency,
            ExchangeRate.is_active.is_(True),
            ExchangeRate.valid_from <= as_of,
            ExchangeRate.valid_to >= as_of,
        )
        .order_by(ExchangeRate.created_at.desc())
    )
    if inverse is not None and Decimal(inverse.rate) > 0:
        return (Decimal("1") / Decimal(inverse.rate)).quantize(
            Decimal("0.000001"), rounding=ROUNDING_MAP.get(rounding_mode, ROUND_HALF_UP)
        )

    # Automatic live market FX rate lookup when no active DB rate exists
    from app.services.fx_service import fetch_live_fx_rate

    live_rate = fetch_live_fx_rate(from_currency, to_currency)
    if live_rate is not None and live_rate > 0:
        return live_rate.quantize(Decimal("0.000001"), rounding=ROUNDING_MAP.get(rounding_mode, ROUND_HALF_UP))

    return None


def _select_rate_cards(
    db: Session,
    *,
    enquiry: Enquiry,
    origin_port_id: uuid.UUID,
    destination_port_id: uuid.UUID,
    pricing_date: date,
    explicit_ids: list[uuid.UUID] | None,
) -> tuple[list[RateCard], list[str]]:
    missing: list[str] = []
    if explicit_ids:
        cards = list(
            db.scalars(
                select(RateCard)
                .options(selectinload(RateCard.components))
                .where(RateCard.id.in_(explicit_ids))
            ).all()
        )
        found_ids = {c.id for c in cards}
        for req_id in explicit_ids:
            if req_id not in found_ids:
                missing.append(f"Selected rate card '{req_id}' does not exist.")
        active_cards: list[RateCard] = []
        for card in cards:
            if not card.is_active:
                missing.append(f"Rate card '{card.rate_code}' is inactive.")
            elif pricing_date < card.valid_from or pricing_date > card.valid_to:
                missing.append(
                    f"Rate card '{card.rate_code}' expired or not yet effective on {pricing_date} "
                    f"(valid {card.valid_from} to {card.valid_to})."
                )
            else:
                active_cards.append(card)
        return active_cards, missing

    # Auto-match active non-expired rate cards for lane, mode, shipment type, and container/customer
    all_lane_cards = list(
        db.scalars(
            select(RateCard)
            .options(selectinload(RateCard.components))
            .where(
                RateCard.is_active.is_(True),
                RateCard.transport_mode == enquiry.transport_mode,
                RateCard.shipment_type == enquiry.shipment_type,
                (RateCard.origin_port_id == origin_port_id) | (RateCard.origin_port_id.is_(None)),
                (RateCard.destination_port_id == destination_port_id) | (RateCard.destination_port_id.is_(None)),
                (RateCard.customer_id == enquiry.customer_id) | (RateCard.customer_id.is_(None)),
            )
        ).all()
    )

    valid_cards: list[RateCard] = []
    expired_codes: list[str] = []
    for card in all_lane_cards:
        if enquiry.shipment_type == "FCL" and card.container_type and card.container_type != enquiry.container_type:
            continue
        if card.valid_from <= pricing_date <= card.valid_to:
            valid_cards.append(card)
        else:
            expired_codes.append(f"{card.rate_code} ({card.valid_from}..{card.valid_to})")

    if not valid_cards:
        if expired_codes:
            missing.append(f"No valid rate cards on {pricing_date}; only expired cards found: {', '.join(expired_codes)}")
        else:
            missing.append(
                f"No active rate cards found for lane {origin_port_id} -> {destination_port_id} "
                f"({enquiry.transport_mode}/{enquiry.shipment_type}/{enquiry.container_type})."
            )
    return valid_cards, missing


def _resolve_quantity(enquiry: Enquiry, comp: RateComponent) -> tuple[Decimal | None, str | None]:
    basis = comp.calc_basis
    if basis == "PER_CONTAINER":
        if enquiry.container_count <= 0:
            return None, f"Component {comp.charge_code} requires container_count > 0."
        return Decimal(enquiry.container_count), None
    if basis == "PER_SHIPMENT":
        return Decimal("1"), None
    if basis == "PER_KG":
        if enquiry.gross_weight_kg <= 0:
            return None, f"Component {comp.charge_code} requires gross_weight_kg > 0."
        return Decimal(enquiry.gross_weight_kg), None
    if basis == "PER_CBM":
        if enquiry.volume_cbm is None or enquiry.volume_cbm <= 0:
            return None, f"Component {comp.charge_code} requires volume_cbm > 0."
        return Decimal(enquiry.volume_cbm), None
    if basis == "PERCENTAGE":
        if enquiry.cargo_value is None or enquiry.cargo_value <= 0:
            return None, f"Component {comp.charge_code} (percentage) requires cargo_value > 0."
        return (Decimal(enquiry.cargo_value) / Decimal("100")), None
    return None, f"Unsupported calc_basis '{basis}' on {comp.charge_code}."


class PricingEngine:
    """Deterministic freight pricing calculator and quotation snapshot generator."""

    @staticmethod
    def generate_quotation(
        db: Session,
        *,
        enquiry_id: uuid.UUID,
        origin_port_id: uuid.UUID,
        destination_port_id: uuid.UUID,
        quote_currency: str,
        markup_percent: Decimal,
        pricing_date: date,
        valid_until: date,
        actor_user_id: uuid.UUID | None,
        rate_card_ids: list[uuid.UUID] | None = None,
        payment_terms: str | None = None,
        excluded_services: list[str] | None = None,
        conditions: str | None = None,
        allow_incomplete_draft: bool = False,
        existing_quotation_id: uuid.UUID | None = None,
    ) -> Quotation:
        enquiry = db.get(Enquiry, enquiry_id)
        if enquiry is None:
            raise NotFoundError("Enquiry", enquiry_id)

        origin_port = db.get(Port, origin_port_id)
        dest_port = db.get(Port, destination_port_id)
        if origin_port is None or dest_port is None:
            raise NotFoundError("Port", origin_port_id if origin_port is None else destination_port_id)

        target_currency_code = quote_currency.upper()
        currency_row = db.get(Currency, target_currency_code)
        if currency_row is None:
            raise DomainError(f"Unsupported quote currency '{target_currency_code}'.", status_code=400)

        company = db.scalars(select(Company).with_for_update()).first()
        if company is None:
            raise DomainError("Company configuration missing.", status_code=500)

        rounding_mode = company.default_rounding_mode
        minor_units = currency_row.minor_units

        if existing_quotation_id:
            quotation = db.get(Quotation, existing_quotation_id)
            if quotation is None:
                raise NotFoundError("Quotation", existing_quotation_id)
            if quotation.offer_status == "ACCEPTED":
                raise ConflictError("Accepted quotations cannot be modified; generate a new quotation instead.")

        cards, missing_components = _select_rate_cards(
            db,
            enquiry=enquiry,
            origin_port_id=origin_port_id,
            destination_port_id=destination_port_id,
            pricing_date=pricing_date,
            explicit_ids=rate_card_ids,
        )

        # Prioritize customer-specific rate components over generic carrier/vendor ones by charge_code
        selected_components: dict[str, tuple[RateCard, RateComponent]] = {}
        # Sort generic first, customer_contract last so customer contract wins on matching charge_code
        ordered_cards = sorted(cards, key=lambda c: (1 if c.customer_id == enquiry.customer_id else 0, c.created_at))
        for card in ordered_cards:
            for comp in card.components:
                incoterms = comp.applicable_incoterms or ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
                if enquiry.incoterm in incoterms:
                    selected_components[comp.charge_code] = (card, comp)

        # Verify mandatory categories for Incoterm
        present_categories = {comp.category for _, comp in selected_components.values()}
        mandatory_cats = MANDATORY_CATEGORIES_BY_INCOTERM.get(
            enquiry.incoterm, {"FREIGHT", "ORIGIN", "DOCUMENTATION", "CUSTOMS"}
        )
        for cat in sorted(mandatory_cats):
            if cat not in present_categories:
                missing_components.append(
                    f"Missing required '{cat}' rate component for Incoterm {enquiry.incoterm}."
                )

        # Calculate every selected component deterministically in Decimal
        calculated_lines: list[CalculatedLine] = []
        has_estimated = False
        included_services: list[str] = []
        user_excluded = list(excluded_services or [])

        for charge_code, (card, comp) in selected_components.items():
            qty, qty_err = _resolve_quantity(enquiry, comp)
            if qty_err or qty is None:
                missing_components.append(qty_err or f"Unable to resolve quantity for {charge_code}.")
                continue

            source_curr = comp.currency_code.upper()
            if comp.calc_basis == "PERCENTAGE" and enquiry.cargo_value_currency:
                source_curr = enquiry.cargo_value_currency.upper()

            fx_rate = resolve_fx_rate(
                db,
                from_currency=source_curr,
                to_currency=target_currency_code,
                as_of=pricing_date,
                rounding_mode=rounding_mode,
            )
            if fx_rate is None:
                missing_components.append(
                    f"Missing valid exchange rate {source_curr}->{target_currency_code} on {pricing_date} "
                    f"(required by {charge_code})."
                )
                continue

            source_currency_row = db.get(Currency, source_curr)
            source_minor_units = source_currency_row.minor_units if source_currency_row else 2
            raw_source_cost = quantize_money(qty * Decimal(comp.unit_rate), source_minor_units, rounding_mode)
            cost_in_source = max(raw_source_cost, Decimal(comp.min_amount))
            cost_in_quote = quantize_money(cost_in_source * fx_rate, minor_units, rounding_mode)
            markup_amt = quantize_money(
                cost_in_quote * Decimal(markup_percent) / Decimal("100"),
                minor_units,
                rounding_mode,
            )
            sell_amt = cost_in_quote + markup_amt
            tax_pct = Decimal(comp.tax_rate_percent)
            tax_amt = quantize_money(sell_amt * tax_pct / Decimal("100"), minor_units, rounding_mode)
            total_amt = sell_amt + tax_amt

            inclusion = "ESTIMATED" if comp.is_estimated else "INCLUDED"
            if comp.is_estimated:
                has_estimated = True
            included_services.append(f"{comp.charge_name} ({comp.category} - {inclusion})")

            calculated_lines.append(
                CalculatedLine(
                    rate_component_id=comp.id,
                    charge_code=comp.charge_code,
                    description=comp.charge_name,
                    category=comp.category,
                    inclusion_status=inclusion,
                    source_reference=f"{card.rate_code} | {card.source_name}",
                    source_currency=source_curr,
                    quantity=qty,
                    unit_rate=Decimal(comp.unit_rate),
                    fx_rate=fx_rate,
                    cost_amount=cost_in_quote,
                    markup_amount=markup_amt,
                    sell_amount=sell_amt,
                    tax_rate_percent=tax_pct,
                    tax_amount=tax_amt,
                    total_amount=total_amt,
                    rate_valid_until=card.valid_to,
                )
            )

        if missing_components and not allow_incomplete_draft:
            raise DomainError(
                "Cannot calculate confirmed commercial quotation: required rate or FX components are missing or expired.",
                code="MISSING_RATE_COMPONENTS",
                status_code=422,
                details={"missing_components": missing_components},
            )

        # Aggregate category subtotals strictly from line sell_amount (before tax) + total tax
        freight_sub = Decimal("0.00")
        origin_sub = Decimal("0.00")
        dest_sub = Decimal("0.00")
        other_sub = Decimal("0.00")
        total_cost = Decimal("0.00")
        total_markup = Decimal("0.00")
        total_tax = Decimal("0.00")
        grand_total = Decimal("0.00")

        for line in calculated_lines:
            if line.category == "FREIGHT":
                freight_sub += line.sell_amount
            elif line.category == "ORIGIN":
                origin_sub += line.sell_amount
            elif line.category == "DESTINATION":
                dest_sub += line.sell_amount
            else:
                other_sub += line.sell_amount
            total_cost += line.cost_amount
            total_markup += line.markup_amount
            total_tax += line.tax_amount
            grand_total += line.total_amount

        total_sell = freight_sub + origin_sub + dest_sub + other_sub
        effective_margin_pct = (
            ((total_markup / total_sell) * Decimal("100")).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            if total_sell > 0
            else Decimal("0.000")
        )

        if missing_components:
            completeness_status = "MISSING_COMPONENTS"
        elif has_estimated:
            completeness_status = "CONTAINS_ESTIMATES"
        else:
            completeness_status = "COMPLETE_VERIFIED"

        needs_approval = False
        approval_reasons: list[str] = []
        if completeness_status == "COMPLETE_VERIFIED":
            if effective_margin_pct < Decimal(company.min_margin_percent):
                needs_approval = True
                approval_reasons.append(
                    f"Margin {effective_margin_pct}% is below company minimum {company.min_margin_percent}%."
                )
            if grand_total > Decimal(company.approval_amount_threshold):
                needs_approval = True
                approval_reasons.append(
                    f"Grand total {grand_total} exceeds approval threshold {company.approval_amount_threshold}."
                )
        if has_estimated:
            needs_approval = True
            approval_reasons.append("Quotation contains estimated charge components.")

        if missing_components:
            offer_status = "DRAFT"
            is_confirmed_offer = False
        elif needs_approval:
            offer_status = "PENDING_APPROVAL"
            is_confirmed_offer = False
        else:
            offer_status = "APPROVED_INTERNAL"
            is_confirmed_offer = True

        # Add automatic excluded notice for categories not quoted (e.g. destination charges under FOB/CFR)
        all_categories = {"FREIGHT", "ORIGIN", "DESTINATION", "CUSTOMS", "DOCUMENTATION", "INLAND"}
        for cat in sorted(all_categories - present_categories):
            user_excluded.append(f"{cat} charges (not included in this {enquiry.incoterm} quotation)")

        any_test = enquiry.is_test_data or any(c.is_test_data for c in cards)
        primary_fx = calculated_lines[0].fx_rate if calculated_lines else Decimal("1.000000")

        if existing_quotation_id:
            quotation = db.get(Quotation, existing_quotation_id)
            assert quotation is not None
            quotation.current_version += 1
            version_no = quotation.current_version
            quotation.currency_code = target_currency_code
            quotation.fx_rate_used = primary_fx
            quotation.freight_subtotal = freight_sub
            quotation.origin_subtotal = origin_sub
            quotation.destination_subtotal = dest_sub
            quotation.other_subtotal = other_sub
            quotation.markup_amount = total_markup
            quotation.tax_total = total_tax
            quotation.grand_total = grand_total
            quotation.completeness_status = completeness_status
            quotation.offer_status = offer_status
            quotation.is_confirmed_offer = is_confirmed_offer
            quotation.valid_until = valid_until
            quotation.payment_terms = payment_terms or company.default_payment_terms
            quotation.included_services = included_services
            quotation.excluded_services = user_excluded
            quotation.conditions = conditions
            quotation.is_test_data = any_test
        else:
            seq = company.quotation_next_seq
            company.quotation_next_seq += 1
            q_num = f"{company.quotation_prefix}{seq:06d}"
            version_no = 1
            quotation = Quotation(
                quotation_number=q_num,
                enquiry_id=enquiry.id,
                customer_id=enquiry.customer_id,
                origin_port_id=origin_port_id,
                destination_port_id=destination_port_id,
                transport_mode=enquiry.transport_mode,
                shipment_type=enquiry.shipment_type,
                incoterm=enquiry.incoterm,
                currency_code=target_currency_code,
                fx_rate_used=primary_fx,
                freight_subtotal=freight_sub,
                origin_subtotal=origin_sub,
                destination_subtotal=dest_sub,
                other_subtotal=other_sub,
                markup_amount=total_markup,
                tax_total=total_tax,
                grand_total=grand_total,
                completeness_status=completeness_status,
                offer_status=offer_status,
                is_confirmed_offer=is_confirmed_offer,
                valid_until=valid_until,
                payment_terms=payment_terms or company.default_payment_terms,
                included_services=included_services,
                excluded_services=user_excluded,
                conditions=conditions,
                current_version=version_no,
                is_test_data=any_test,
                created_by=actor_user_id,
            )
            db.add(quotation)
            db.flush()

        for line in calculated_lines:
            db.add(
                QuotationItem(
                    quotation_id=quotation.id,
                    version_no=version_no,
                    rate_component_id=line.rate_component_id,
                    charge_code=line.charge_code,
                    description=line.description,
                    category=line.category,
                    inclusion_status=line.inclusion_status,
                    source_reference=line.source_reference,
                    source_currency=line.source_currency,
                    quantity=line.quantity,
                    unit_rate=line.unit_rate,
                    fx_rate=line.fx_rate,
                    cost_amount=line.cost_amount,
                    markup_amount=line.markup_amount,
                    sell_amount=line.sell_amount,
                    tax_rate_percent=line.tax_rate_percent,
                    tax_amount=line.tax_amount,
                    total_amount=line.total_amount,
                    rate_valid_until=line.rate_valid_until,
                )
            )

        snapshot = {
            "engine_version": ENGINE_VERSION,
            "pricing_date": str(pricing_date),
            "quote_currency": target_currency_code,
            "markup_percent": str(markup_percent),
            "effective_margin_percent": str(effective_margin_pct),
            "rounding_mode": rounding_mode,
            "completeness_status": completeness_status,
            "is_confirmed_offer": is_confirmed_offer,
            "total_cost": str(total_cost),
            "total_sell": str(total_sell),
            "tax_total": str(total_tax),
            "grand_total": str(grand_total),
            "calculated_at": datetime.now(UTC).isoformat(),
            "lines": [
                {
                    "charge_code": line_item.charge_code,
                    "source_reference": line_item.source_reference,
                    "source_currency": line_item.source_currency,
                    "quantity": str(line_item.quantity),
                    "unit_rate": str(line_item.unit_rate),
                    "fx_rate": str(line_item.fx_rate),
                    "cost_amount": str(line_item.cost_amount),
                    "markup_amount": str(line_item.markup_amount),
                    "sell_amount": str(line_item.sell_amount),
                    "tax_amount": str(line_item.tax_amount),
                    "total_amount": str(line_item.total_amount),
                    "inclusion_status": line_item.inclusion_status,
                }
                for line_item in calculated_lines
            ],
        }
        db.add(
            QuotationVersion(
                quotation_id=quotation.id,
                version_no=version_no,
                calculation_engine_version=ENGINE_VERSION,
                rounding_mode=rounding_mode,
                snapshot_payload=snapshot,
                missing_components=missing_components,
                created_by=actor_user_id,
            )
        )

        if needs_approval and not missing_components:
            db.add(
                ApprovalRequest(
                    request_type="QUOTATION_ESTIMATE" if has_estimated else "QUOTATION_MARGIN",
                    entity_type="quotation",
                    entity_id=quotation.id,
                    requested_by=actor_user_id,
                    required_role="OPERATIONS_MANAGER",
                    status="PENDING",
                    summary="; ".join(approval_reasons),
                )
            )

        enquiry.status = "QUOTED" if not missing_components else "PRICING_INCOMPLETE"
        db.flush()
        return quotation
