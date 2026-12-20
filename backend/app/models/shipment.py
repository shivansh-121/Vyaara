"""Booking, shipment, container, and milestone models."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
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

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quotations.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    quotation_version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("carriers.id", ondelete="RESTRICT")
    )
    carrier_booking_ref: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(32), default="PENDING_CARRIER", nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ConsolidationGroup(Base):
    """Master LCL console grouping multiple house shipments under a shared container & MBL."""

    __tablename__ = "consolidation_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    consolidation_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    mbl_number: Mapped[str | None] = mapped_column(String(64))
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("carriers.id", ondelete="SET NULL")
    )
    pol_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    pod_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    container_number: Mapped[str | None] = mapped_column(String(32))
    container_type: Mapped[str] = mapped_column(String(24), default="40HC", nullable=False)
    vessel_name: Mapped[str | None] = mapped_column(String(160))
    voyage_number: Mapped[str | None] = mapped_column(String(64))
    etd: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_master_cost_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="PLANNING", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bookings.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shipper_name: Mapped[str] = mapped_column(String(255), nullable=False)
    consignee_name: Mapped[str] = mapped_column(String(255), nullable=False)
    origin_city: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_city: Mapped[str] = mapped_column(String(120), nullable=False)
    pol_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    pod_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ports.id", ondelete="RESTRICT"), nullable=False
    )
    transport_mode: Mapped[str] = mapped_column(String(24), default="SEA", nullable=False)
    operation_type: Mapped[str] = mapped_column(String(24), default="EXPORT", nullable=False)
    shipment_type: Mapped[str] = mapped_column(String(16), default="FCL", nullable=False)
    consolidation_group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("consolidation_groups.id", ondelete="SET NULL"), index=True
    )
    incoterm: Mapped[str] = mapped_column(String(16), nullable=False)
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("carriers.id", ondelete="RESTRICT")
    )
    vessel_name: Mapped[str | None] = mapped_column(String(160))
    voyage_number: Mapped[str | None] = mapped_column(String(64))
    carrier_booking_ref: Mapped[str | None] = mapped_column(String(120))
    etd: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atd: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ata: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), default="BOOKED", nullable=False, index=True)
    cargo_description: Mapped[str] = mapped_column(Text, nullable=False)
    total_packages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_gross_weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), default=Decimal("0.0000"), nullable=False
    )
    total_volume_cbm: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    is_test_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    containers: Mapped[list["Container"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )
    milestones: Mapped[list["ShipmentMilestone"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan", order_by="ShipmentMilestone.event_time"
    )


class Container(Base):
    __tablename__ = "containers"
    __table_args__ = (UniqueConstraint("shipment_id", "container_number", name="uq_shipment_container"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    container_number: Mapped[str] = mapped_column(String(32), nullable=False)
    container_type: Mapped[str] = mapped_column(String(24), nullable=False)
    seal_number: Mapped[str | None] = mapped_column(String(64))
    tare_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    vgm_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    packages_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gross_weight_kg: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    volume_cbm: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    free_days_pol: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    free_days_pod: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    gate_out_empty_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gate_in_pol_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discharged_pod_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    empty_returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    shipment: Mapped["Shipment"] = relationship(back_populates="containers")


class ShipmentMilestone(Base):
    __tablename__ = "shipment_milestones"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    milestone_code: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str] = mapped_column(String(160), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_actual: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="MANUAL_VERIFIED", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    shipment: Mapped["Shipment"] = relationship(back_populates="milestones")
