"""Company configuration and master reference data models."""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, JSONBType


def utcnow() -> datetime:
    return datetime.now(UTC)


class Company(Base):
    """Operator company settings; never initialized with fictional business defaults."""

    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    legal_name: Mapped[str | None] = mapped_column(String(255))
    trade_name: Mapped[str | None] = mapped_column(String(255))
    registered_address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country_code: Mapped[str | None] = mapped_column(String(2), ForeignKey("countries.code", ondelete="RESTRICT"))
    gstin: Mapped[str | None] = mapped_column(String(15))
    iec_code: Mapped[str | None] = mapped_column(String(10))
    pan: Mapped[str | None] = mapped_column(String(10))
    logo_object_key: Mapped[str | None] = mapped_column(String(512))
    bank_name: Mapped[str | None] = mapped_column(String(160))
    bank_account_name: Mapped[str | None] = mapped_column(String(160))
    bank_account_number: Mapped[str | None] = mapped_column(String(64))
    bank_ifsc: Mapped[str | None] = mapped_column(String(20))
    bank_swift: Mapped[str | None] = mapped_column(String(20))
    default_currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), default="INR", nullable=False
    )
    supported_currencies: Mapped[list[str]] = mapped_column(JSONBType, default=lambda: ["INR", "USD", "AED"])
    quotation_prefix: Mapped[str] = mapped_column(String(24), default="QT-", nullable=False)
    quotation_next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    invoice_prefix: Mapped[str] = mapped_column(String(24), default="INV-", nullable=False)
    invoice_next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    shipment_prefix: Mapped[str] = mapped_column(String(24), default="SHP-", nullable=False)
    shipment_next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    booking_prefix: Mapped[str] = mapped_column(String(24), default="BKG-", nullable=False)
    booking_next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    enquiry_prefix: Mapped[str] = mapped_column(String(24), default="ENQ-", nullable=False)
    enquiry_next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    default_rounding_mode: Mapped[str] = mapped_column(String(32), default="ROUND_HALF_UP", nullable=False)
    default_payment_terms: Mapped[str | None] = mapped_column(Text)
    min_margin_percent: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    approval_amount_threshold: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("500000.00"), nullable=False
    )
    is_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Country(Base):
    __tablename__ = "countries"

    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Currency(Base):
    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    symbol: Mapped[str] = mapped_column(String(8), nullable=False)
    minor_units: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (
        CheckConstraint("rate > 0", name="fx_rate_positive"),
        CheckConstraint("valid_to >= valid_from", name="fx_valid_dates"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    base_currency: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False, index=True
    )
    quote_currency: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), nullable=False, index=True
    )
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    source: Mapped[str] = mapped_column(String(160), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Port(Base):
    __tablename__ = "ports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    unlocode: Mapped[str] = mapped_column(String(10), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str | None] = mapped_column(String(120))
    country_code: Mapped[str] = mapped_column(
        String(2), ForeignKey("countries.code", ondelete="RESTRICT"), nullable=False
    )
    port_type: Mapped[str] = mapped_column(String(24), default="SEA", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Carrier(Base):
    __tablename__ = "carriers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scac_code: Mapped[str | None] = mapped_column(String(16), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    carrier_type: Mapped[str] = mapped_column(String(32), default="SEA_LINE", nullable=False)
    website: Mapped[str | None] = mapped_column(String(255))
    tracking_url_template: Mapped[str | None] = mapped_column(String(512))
    api_integration_status: Mapped[str] = mapped_column(
        String(48), default="PENDING_AUTHORIZED_CREDENTIALS", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    vendor_type: Mapped[str] = mapped_column(String(40), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    pan: Mapped[str | None] = mapped_column(String(10))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), default="INR", nullable=False
    )
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CargoCategory(Base):
    __tablename__ = "cargo_categories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    requires_dg_check: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_temp_control: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class HSCode(Base):
    __tablename__ = "hs_codes"
    __table_args__ = (UniqueConstraint("code", name="uq_hs_code"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    chapter: Mapped[str] = mapped_column(String(8), nullable=False)
    export_policy_note: Mapped[str | None] = mapped_column(Text)
    requires_license: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gst_rate_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
