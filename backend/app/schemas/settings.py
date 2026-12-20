"""Company settings, approval request, and audit log schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CompanySettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    legal_name: str | None = None
    trade_name: str | None = None
    registered_address: str | None = None
    city: str | None = None
    state: str | None = None
    country_code: str | None = None
    gstin: str | None = None
    iec_code: str | None = None
    pan: str | None = None
    logo_object_key: str | None = None
    bank_name: str | None = None
    bank_account_name: str | None = None
    bank_account_number: str | None = None
    bank_ifsc: str | None = None
    bank_swift: str | None = None
    default_currency_code: str
    supported_currencies: list[str]
    quotation_prefix: str
    quotation_next_seq: int
    invoice_prefix: str
    invoice_next_seq: int
    shipment_prefix: str
    shipment_next_seq: int
    booking_prefix: str
    booking_next_seq: int
    enquiry_prefix: str
    enquiry_next_seq: int
    default_rounding_mode: str
    default_payment_terms: str | None = None
    min_margin_percent: Decimal
    approval_amount_threshold: Decimal
    is_configured: bool
    updated_at: datetime


class CompanySettingsUpdate(BaseModel):
    legal_name: str = Field(min_length=2, max_length=255)
    trade_name: str | None = Field(default=None, max_length=255)
    registered_address: str = Field(min_length=5)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
    iec_code: str | None = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    pan: str | None = Field(default=None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")
    bank_name: str | None = Field(default=None, max_length=160)
    bank_account_name: str | None = Field(default=None, max_length=160)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_ifsc: str | None = Field(default=None, max_length=20)
    bank_swift: str | None = Field(default=None, max_length=20)
    default_currency_code: str = Field(default="INR", min_length=3, max_length=3)
    supported_currencies: list[str] = Field(default_factory=lambda: ["INR", "USD", "AED"])
    quotation_prefix: str = Field(default="QT-", min_length=1, max_length=24)
    invoice_prefix: str = Field(default="INV-", min_length=1, max_length=24)
    shipment_prefix: str = Field(default="SHP-", min_length=1, max_length=24)
    booking_prefix: str = Field(default="BKG-", min_length=1, max_length=24)
    enquiry_prefix: str = Field(default="ENQ-", min_length=1, max_length=24)
    default_rounding_mode: str = Field(default="ROUND_HALF_UP")
    default_payment_terms: str | None = None
    min_margin_percent: Decimal = Field(default=Decimal("0.000"), ge=0, le=100)
    approval_amount_threshold: Decimal = Field(default=Decimal("500000.00"), ge=0)

    @field_validator("gstin", "iec_code", "pan", mode="before")
    @classmethod
    def _normalize_codes(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip().upper()
            return cleaned or None
        return v


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_role: str | None = None
    action: str
    entity_type: str
    entity_id: str
    before_state: dict | None = None
    after_state: dict | None = None
    reason: str | None = None
    ip_address: str | None = None
    request_id: str | None = None
    created_at: datetime


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_type: str
    entity_type: str
    entity_id: uuid.UUID
    requested_by: uuid.UUID | None = None
    required_role: str
    status: str
    summary: str
    decision_by: uuid.UUID | None = None
    decision_notes: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class ApprovalDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|REJECTED)$")
    notes: str | None = None
