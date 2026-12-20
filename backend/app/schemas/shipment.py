"""Booking, shipment, container, and milestone schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class BookingCreate(BaseModel):
    quotation_id: uuid.UUID
    carrier_id: uuid.UUID | None = None
    carrier_booking_ref: str | None = Field(default=None, max_length=120)
    confirm_immediately: bool = False
    vessel_name: str | None = Field(default=None, max_length=160)
    voyage_number: str | None = Field(default=None, max_length=64)
    etd: datetime | None = None
    eta: datetime | None = None


class BookingConfirm(BaseModel):
    carrier_id: uuid.UUID | None = None
    carrier_booking_ref: str = Field(min_length=2, max_length=120)
    vessel_name: str | None = Field(default=None, max_length=160)
    voyage_number: str | None = Field(default=None, max_length=64)
    etd: datetime | None = None
    eta: datetime | None = None


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    booking_number: str
    quotation_id: uuid.UUID
    quotation_version_no: int
    customer_id: uuid.UUID
    carrier_id: uuid.UUID | None = None
    carrier_booking_ref: str | None = None
    status: str
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    created_at: datetime


class ContainerCreate(BaseModel):
    container_number: str = Field(min_length=4, max_length=32)
    container_type: str = Field(min_length=2, max_length=24)
    seal_number: str | None = Field(default=None, max_length=64)
    tare_weight_kg: Decimal | None = Field(default=None, ge=0)
    vgm_weight_kg: Decimal | None = Field(default=None, ge=0)
    packages_count: int = Field(default=0, ge=0)
    gross_weight_kg: Decimal = Field(default=Decimal("0.0000"), ge=0)
    volume_cbm: Decimal | None = Field(default=None, ge=0)
    free_days_pol: int = Field(default=7, ge=0, le=90)
    free_days_pod: int = Field(default=7, ge=0, le=90)
    gate_out_empty_at: datetime | None = None
    gate_in_pol_at: datetime | None = None
    discharged_pod_at: datetime | None = None
    empty_returned_at: datetime | None = None


class ContainerUpdate(BaseModel):
    seal_number: str | None = Field(default=None, max_length=64)
    vgm_weight_kg: Decimal | None = Field(default=None, ge=0)
    free_days_pol: int | None = Field(default=None, ge=0, le=90)
    free_days_pod: int | None = Field(default=None, ge=0, le=90)
    gate_out_empty_at: datetime | None = None
    gate_in_pol_at: datetime | None = None
    discharged_pod_at: datetime | None = None
    empty_returned_at: datetime | None = None


class ContainerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_id: uuid.UUID
    container_number: str
    container_type: str
    seal_number: str | None = None
    tare_weight_kg: Decimal | None = None
    vgm_weight_kg: Decimal | None = None
    packages_count: int
    gross_weight_kg: Decimal
    volume_cbm: Decimal | None = None
    free_days_pol: int = 7
    free_days_pod: int = 7
    gate_out_empty_at: datetime | None = None
    gate_in_pol_at: datetime | None = None
    discharged_pod_at: datetime | None = None
    empty_returned_at: datetime | None = None


class MilestoneCreate(BaseModel):
    milestone_code: str = Field(
        pattern=r"^(BOOKING_CONFIRMED|EMPTY_CONTAINER_PICKUP|FACTORY_STUFFING|GATE_IN_POL|CUSTOMS_CLEARED_LEO|VESSEL_LOADED|VESSEL_DEPARTED|TRANSSHIPMENT|VESSEL_ARRIVED_POD|DISCHARGED|DELIVERED|OTHER)$"
    )
    title: str = Field(min_length=2, max_length=160)
    location: str = Field(min_length=2, max_length=160)
    event_time: datetime
    is_actual: bool = True
    notes: str | None = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_id: uuid.UUID
    milestone_code: str
    title: str
    location: str
    event_time: datetime
    is_actual: bool
    source: str
    notes: str | None = None
    created_at: datetime


class ShipmentUpdate(BaseModel):
    carrier_id: uuid.UUID | None = None
    vessel_name: str | None = None
    voyage_number: str | None = None
    carrier_booking_ref: str | None = None
    etd: datetime | None = None
    eta: datetime | None = None
    status: str | None = Field(
        default=None,
        pattern=r"^(BOOKED|STUFFING|GATE_IN|CUSTOMS_IN_PROGRESS|CUSTOMS_CLEARED|LOADED_ON_VESSEL|IN_TRANSIT|ARRIVED_POD|DISCHARGED|DELIVERED|CLOSED)$",
    )


class ShipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_reference: str
    booking_id: uuid.UUID
    customer_id: uuid.UUID
    shipper_name: str
    consignee_name: str
    origin_city: str
    destination_city: str
    pol_id: uuid.UUID
    pod_id: uuid.UUID
    transport_mode: str
    operation_type: str
    shipment_type: str
    consolidation_group_id: uuid.UUID | None = None
    incoterm: str
    carrier_id: uuid.UUID | None = None
    vessel_name: str | None = None
    voyage_number: str | None = None
    carrier_booking_ref: str | None = None
    etd: datetime | None = None
    atd: datetime | None = None
    eta: datetime | None = None
    ata: datetime | None = None
    status: str
    cargo_description: str
    total_packages: int
    total_gross_weight_kg: Decimal
    total_volume_cbm: Decimal | None = None
    is_test_data: bool
    created_at: datetime
    containers: list[ContainerOut] = []
    milestones: list[MilestoneOut] = []


class ConsolidationGroupCreate(BaseModel):
    mbl_number: str | None = Field(default=None, max_length=64)
    carrier_id: uuid.UUID | None = None
    pol_id: uuid.UUID
    pod_id: uuid.UUID
    container_number: str | None = Field(default=None, max_length=32)
    container_type: str = Field(default="40HC", max_length=24)
    vessel_name: str | None = Field(default=None, max_length=160)
    voyage_number: str | None = Field(default=None, max_length=64)
    etd: datetime | None = None
    eta: datetime | None = None
    total_master_cost_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str | None = None


class ConsolidationAssignShipments(BaseModel):
    shipment_ids: list[uuid.UUID] = Field(min_length=1)


class ConsolidationGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    consolidation_ref: str
    mbl_number: str | None = None
    carrier_id: uuid.UUID | None = None
    pol_id: uuid.UUID
    pod_id: uuid.UUID
    container_number: str | None = None
    container_type: str
    vessel_name: str | None = None
    voyage_number: str | None = None
    etd: datetime | None = None
    eta: datetime | None = None
    total_master_cost_inr: Decimal
    status: str
    notes: str | None = None
    created_at: datetime
