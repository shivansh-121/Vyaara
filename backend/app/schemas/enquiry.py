"""Enquiry and attachment Pydantic schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EnquiryAttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    enquiry_id: uuid.UUID
    attachment_type: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    created_at: datetime


class EnquiryCreate(BaseModel):
    customer_id: uuid.UUID | None = None  # Auto-bound when caller has CUSTOMER role
    shipper_name: str = Field(min_length=2, max_length=255)
    consignee_name: str = Field(min_length=2, max_length=255)
    origin_city: str = Field(min_length=2, max_length=120)
    origin_port_id: uuid.UUID | None = None
    destination_city: str = Field(min_length=2, max_length=120)
    destination_port_id: uuid.UUID | None = None
    transport_mode: str = Field(default="SEA", pattern=r"^(SEA|AIR|ROAD|RAIL)$")
    operation_type: str = Field(default="EXPORT", pattern=r"^(EXPORT|IMPORT|CROSS_TRADE)$")
    shipment_type: str = Field(default="FCL", pattern=r"^(FCL|LCL|AIR_CARGO|BULK)$")
    cargo_category_id: uuid.UUID | None = None
    cargo_description: str = Field(min_length=3)
    hs_code: str | None = Field(default=None, max_length=16)
    package_count: int = Field(ge=0)
    gross_weight_kg: Decimal = Field(gt=0)
    net_weight_kg: Decimal = Field(ge=0)
    dimensions_note: str | None = None
    volume_cbm: Decimal | None = Field(default=None, ge=0)
    container_type: str | None = Field(default="20GP", max_length=24)
    container_count: int = Field(default=1, ge=0, le=500)
    cargo_value: Decimal | None = Field(default=None, ge=0)
    cargo_value_currency: str | None = Field(default="USD", min_length=3, max_length=3)
    incoterm: str = Field(pattern=r"^(EXW|FCA|FOB|CFR|CIF|DAP|DDP)$")
    is_dangerous_goods: bool = False
    dg_un_number: str | None = Field(default=None, max_length=16)
    dg_class: str | None = Field(default=None, max_length=32)
    preferred_shipment_date: date | None = None
    notes: str | None = None
    is_test_data: bool = False

    @model_validator(mode="after")
    def validate_cargo_rules(self):
        if self.net_weight_kg > self.gross_weight_kg:
            raise ValueError("net_weight_kg cannot exceed gross_weight_kg")
        if self.shipment_type == "FCL" and (not self.container_type or self.container_count < 1):
            raise ValueError("FCL enquiries require container_type and container_count >= 1")
        if self.shipment_type == "LCL" and (self.volume_cbm is None or self.volume_cbm <= 0):
            raise ValueError("LCL enquiries require volume_cbm > 0")
        if self.is_dangerous_goods and not (self.dg_un_number or self.dg_class):
            raise ValueError("Dangerous goods declaration requires UN number or IMDG class")
        return self


class EnquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    enquiry_number: str
    customer_id: uuid.UUID
    shipper_name: str
    consignee_name: str
    origin_city: str
    origin_port_id: uuid.UUID | None = None
    destination_city: str
    destination_port_id: uuid.UUID | None = None
    transport_mode: str
    operation_type: str
    shipment_type: str
    cargo_category_id: uuid.UUID | None = None
    cargo_description: str
    hs_code: str | None = None
    package_count: int
    gross_weight_kg: Decimal
    net_weight_kg: Decimal
    dimensions_note: str | None = None
    volume_cbm: Decimal | None = None
    container_type: str | None = None
    container_count: int
    cargo_value: Decimal | None = None
    cargo_value_currency: str | None = None
    incoterm: str
    is_dangerous_goods: bool
    dg_un_number: str | None = None
    dg_class: str | None = None
    preferred_shipment_date: date | None = None
    status: str
    notes: str | None = None
    is_test_data: bool
    created_at: datetime
    attachments: list[EnquiryAttachmentOut] = []
