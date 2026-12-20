"""Rate cards, rate components, quotations, items, and immutable calculation snapshots."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONBType


def utcnow() -> datetime:
    return datetime.now(UTC)


class RateCard(Base):
    __tablename__ = "rate_cards"
    __table_args__ = (CheckConstraint("valid_to >= valid_from", name="rate_card_valid_dates"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rate_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("carriers.id", ondelete="RESTRICT")
    )
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vendors.id", ondelete="RESTRICT")
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT")
    )
    origin_port_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), index=True
    )
    destination_port_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), index=True
    )
    transport_mode: Mapped[str] = mapped_column(String(24), default="SEA", nullable=False)
    shipment_type: Mapped[str] = mapped_column(String(16), default="FCL", nullable=False)
    container_type: Mapped[str | None] = mapped_column(String(24))
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    conditions: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    components: Mapped[list["RateComponent"]] = relationship(
        back_populates="rate_card", cascade="all, delete-orphan"
    )


class RateComponent(Base):
    __tablename__ = "rate_components"
    __table_args__ = (
        CheckConstraint("unit_rate >= 0", name="rate_component_nonneg"),
        CheckConstraint("min_amount >= 0", name="rate_component_min_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rate_card_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("rate_cards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    charge_code: Mapped[str] = mapped_column(String(40), nullable=False)
    charge_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    calc_basis: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    min_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False
    )
    tax_rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    applicable_incoterms: Mapped[list[str]] = mapped_column(
        JSONBType, default=lambda: ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
    )
    mandatory_for_incoterms: Mapped[list[str]] = mapped_column(JSONBType, default=list)
    notes: Mapped[str | None] = mapped_column(Text)

    rate_card: Mapped["RateCard"] = relationship(back_populates="components")


class Quotation(Base):
    __tablename__ = "quotations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quotation_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    enquiry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("enquiries.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    origin_port_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    destination_port_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    transport_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    shipment_type: Mapped[str] = mapped_column(String(16), nullable=False)
    incoterm: Mapped[str] = mapped_column(String(16), nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False
    )
    fx_rate_used: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("1.000000"), nullable=False)
    freight_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    origin_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    destination_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    other_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    markup_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    completeness_status: Mapped[str] = mapped_column(String(32), nullable=False)
    offer_status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)
    is_confirmed_offer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    included_services: Mapped[list[str]] = mapped_column(JSONBType, default=list)
    excluded_services: Mapped[list[str]] = mapped_column(JSONBType, default=list)
    conditions: Mapped[str | None] = mapped_column(Text)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    items: Mapped[list["QuotationItem"]] = relationship(back_populates="quotation", cascade="all, delete-orphan")
    versions: Mapped[list["QuotationVersion"]] = relationship(
        back_populates="quotation", cascade="all, delete-orphan"
    )


class QuotationItem(Base):
    __tablename__ = "quotation_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    rate_component_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("rate_components.id", ondelete="SET NULL")
    )
    charge_code: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    inclusion_status: Mapped[str] = mapped_column(String(24), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    source_currency: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    cost_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    markup_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    sell_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tax_rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    rate_valid_until: Mapped[date | None] = mapped_column(Date)

    quotation: Mapped["Quotation"] = relationship(back_populates="items")


class QuotationVersion(Base):
    __tablename__ = "quotation_versions"
    __table_args__ = (UniqueConstraint("quotation_id", "version_no", name="uq_quotation_version"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    calculation_engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    rounding_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_payload: Mapped[dict] = mapped_column(JSONBType, nullable=False)
    missing_components: Mapped[list] = mapped_column(JSONBType, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    quotation: Mapped["Quotation"] = relationship(back_populates="versions")
