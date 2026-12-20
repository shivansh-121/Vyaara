"""Customer enquiry and attachment models."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Enquiry(Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        CheckConstraint("package_count >= 0", name="enquiry_packages_nonneg"),
        CheckConstraint("gross_weight_kg >= 0", name="enquiry_gross_weight_nonneg"),
        CheckConstraint("net_weight_kg >= 0", name="enquiry_net_weight_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enquiry_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    shipper_name: Mapped[str] = mapped_column(String(255), nullable=False)
    consignee_name: Mapped[str] = mapped_column(String(255), nullable=False)
    origin_city: Mapped[str] = mapped_column(String(120), nullable=False)
    origin_port_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), index=True
    )
    destination_city: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_port_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), index=True
    )
    transport_mode: Mapped[str] = mapped_column(String(24), default="SEA", nullable=False)
    operation_type: Mapped[str] = mapped_column(String(24), default="EXPORT", nullable=False)
    shipment_type: Mapped[str] = mapped_column(String(16), default="FCL", nullable=False)
    cargo_category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cargo_categories.id", ondelete="RESTRICT")
    )
    cargo_description: Mapped[str] = mapped_column(Text, nullable=False)
    hs_code: Mapped[str | None] = mapped_column(String(16))
    package_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gross_weight_kg: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    net_weight_kg: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    dimensions_note: Mapped[str | None] = mapped_column(Text)
    volume_cbm: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    container_type: Mapped[str | None] = mapped_column(String(24))
    container_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cargo_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    cargo_value_currency: Mapped[str | None] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT")
    )
    incoterm: Mapped[str] = mapped_column(String(16), nullable=False)
    is_dangerous_goods: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dg_un_number: Mapped[str | None] = mapped_column(String(16))
    dg_class: Mapped[str | None] = mapped_column(String(32))
    preferred_shipment_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default="SUBMITTED", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    attachments: Mapped[list["EnquiryAttachment"]] = relationship(
        back_populates="enquiry", cascade="all, delete-orphan"
    )


class EnquiryAttachment(Base):
    __tablename__ = "enquiry_attachments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enquiry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("enquiries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attachment_type: Mapped[str] = mapped_column(String(40), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    enquiry: Mapped["Enquiry"] = relationship(back_populates="attachments")
