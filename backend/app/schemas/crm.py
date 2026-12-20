"""Customer Relationship Management and KYC schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerContactCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    designation: str | None = Field(default=None, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    is_primary: bool = False
    receives_notifications: bool = True


class CustomerContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_id: uuid.UUID
    full_name: str
    designation: str | None = None
    email: str
    phone: str | None = None
    is_primary: bool
    receives_notifications: bool


class CustomerKycDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_id: uuid.UUID
    doc_type: str
    file_name: str
    sha256_hash: str
    verification_status: str
    verified_by: uuid.UUID | None = None
    verified_at: datetime | None = None
    created_at: datetime


class KycVerificationDecision(BaseModel):
    status: str = Field(pattern=r"^(VERIFIED|REJECTED|UNDER_REVIEW)$")


class CustomerCreate(BaseModel):
    customer_code: str = Field(min_length=2, max_length=40)
    legal_name: str = Field(min_length=2, max_length=255)
    trade_name: str | None = Field(default=None, max_length=255)
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
    iec_code: str | None = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    pan: str | None = Field(default=None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")
    billing_address: str | None = None
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    default_currency_code: str = Field(default="INR", min_length=3, max_length=3)
    credit_limit: Decimal = Field(default=Decimal("0.00"), ge=0)
    payment_terms_days: int = Field(default=0, ge=0, le=365)
    commercial_conditions: str | None = None
    is_test_data: bool = False
    contacts: list[CustomerContactCreate] = Field(default_factory=list)

    @field_validator("gstin", "iec_code", "pan", mode="before")
    @classmethod
    def _normalize_codes(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip().upper()
            return cleaned or None
        return v


class CustomerUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=2, max_length=255)
    trade_name: str | None = None
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
    iec_code: str | None = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    pan: str | None = Field(default=None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")
    billing_address: str | None = None
    city: str | None = None
    state: str | None = None
    default_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    credit_limit: Decimal | None = Field(default=None, ge=0)
    payment_terms_days: int | None = Field(default=None, ge=0, le=365)
    commercial_conditions: str | None = None
    is_active: bool | None = None

    @field_validator("gstin", "iec_code", "pan", mode="before")
    @classmethod
    def _normalize_codes(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip().upper()
            return cleaned or None
        return v


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_code: str
    legal_name: str
    trade_name: str | None = None
    gstin: str | None = None
    iec_code: str | None = None
    pan: str | None = None
    billing_address: str | None = None
    city: str | None = None
    state: str | None = None
    country_code: str
    default_currency_code: str
    credit_limit: Decimal
    payment_terms_days: int
    kyc_status: str
    commercial_conditions: str | None = None
    is_test_data: bool
    is_active: bool
    created_at: datetime
    contacts: list[CustomerContactOut] = []
    kyc_documents: list[CustomerKycDocumentOut] = []
