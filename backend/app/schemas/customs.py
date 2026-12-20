"""Customs coordination and compliance checklist schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CustomsChecklistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customs_record_id: uuid.UUID
    item_code: str
    item_label: str
    is_mandatory: bool
    status: str
    remarks: str | None = None
    checked_by: uuid.UUID | None = None
    checked_at: datetime | None = None


class CustomsChecklistUpdate(BaseModel):
    status: str = Field(pattern=r"^(PENDING|PASSED|FAILED|WAIVED)$")
    remarks: str | None = None


class CustomsRecordUpdate(BaseModel):
    customs_broker_vendor_id: uuid.UUID | None = None
    iec_verified: bool | None = None
    iec_number: str | None = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    ad_code: str | None = Field(default=None, max_length=32)
    hs_code: str | None = Field(default=None, max_length=16)
    restricted_goods_checked: bool | None = None
    restricted_goods_status: str | None = Field(
        default=None, pattern=r"^(PENDING_CHECK|CLEAR|RESTRICTED_LICENSE_REQUIRED|PROHIBITED)$"
    )
    license_required: bool | None = None
    license_reference: str | None = None
    shipping_bill_number: str | None = Field(default=None, max_length=64)
    shipping_bill_date: date | None = None
    leo_number: str | None = Field(default=None, max_length=64)
    leo_date: date | None = None
    esanchit_irn: str | None = Field(default=None, max_length=80)
    examination_status: str | None = Field(
        default=None, pattern=r"^(NOT_APPLICABLE|PENDING|IN_PROGRESS|CLEARED|HOLD)$"
    )
    duty_tax_amount: Decimal | None = Field(default=None, ge=0)
    duty_currency: str | None = Field(default=None, min_length=3, max_length=3)
    clearance_status: str | None = Field(
        default=None,
        pattern=r"^(NOT_STARTED|DOCS_PENDING|READY_FOR_FILING|FILED_AUTHORIZED_CHANNEL|EXAMINATION|CLEARED|HOLD)$",
    )
    notes: str | None = None


class CustomsRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_id: uuid.UUID
    customs_broker_vendor_id: uuid.UUID | None = None
    iec_verified: bool
    iec_number: str | None = None
    ad_code: str | None = None
    hs_code: str | None = None
    restricted_goods_checked: bool
    restricted_goods_status: str
    license_required: bool
    license_reference: str | None = None
    shipping_bill_number: str | None = None
    shipping_bill_date: date | None = None
    leo_number: str | None = None
    leo_date: date | None = None
    esanchit_irn: str | None = None
    examination_status: str
    duty_tax_amount: Decimal
    duty_currency: str
    clearance_status: str
    external_channel_status: str
    notes: str | None = None
    updated_at: datetime
    checklists: list[CustomsChecklistOut] = []
