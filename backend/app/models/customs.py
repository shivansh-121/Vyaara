"""Indian export customs coordination and compliance checklist models."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class CustomsRecord(Base):
    __tablename__ = "customs_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    customs_broker_vendor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vendors.id", ondelete="RESTRICT")
    )
    iec_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    iec_number: Mapped[str | None] = mapped_column(String(10))
    ad_code: Mapped[str | None] = mapped_column(String(32))
    hs_code: Mapped[str | None] = mapped_column(String(16))
    restricted_goods_checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    restricted_goods_status: Mapped[str] = mapped_column(String(32), default="PENDING_CHECK", nullable=False)
    license_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license_reference: Mapped[str | None] = mapped_column(String(120))
    shipping_bill_number: Mapped[str | None] = mapped_column(String(64), index=True)
    shipping_bill_date: Mapped[date | None] = mapped_column(Date)
    leo_number: Mapped[str | None] = mapped_column(String(64))
    leo_date: Mapped[date | None] = mapped_column(Date)
    esanchit_irn: Mapped[str | None] = mapped_column(String(80))
    examination_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    duty_tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    duty_currency: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code", ondelete="RESTRICT"), default="INR", nullable=False
    )
    clearance_status: Mapped[str] = mapped_column(String(40), default="NOT_STARTED", nullable=False, index=True)
    external_channel_status: Mapped[str] = mapped_column(
        String(64), default="PENDING_AUTHORIZED_ICEGATE_CREDENTIALS", nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    checklists: Mapped[list["CustomsChecklist"]] = relationship(
        back_populates="customs_record", cascade="all, delete-orphan"
    )


class CustomsChecklist(Base):
    __tablename__ = "customs_checklists"
    __table_args__ = (UniqueConstraint("customs_record_id", "item_code", name="uq_customs_checklist_item"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customs_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customs_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_code: Mapped[str] = mapped_column(String(64), nullable=False)
    item_label: Mapped[str] = mapped_column(String(200), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text)
    checked_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customs_record: Mapped["CustomsRecord"] = relationship(back_populates="checklists")
