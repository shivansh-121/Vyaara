"""Master reference data schemas: countries, currencies, FX rates, ports, carriers, vendors, cargo, HS codes."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CountryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    region: str | None = None
    is_active: bool


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    symbol: str
    minor_units: int
    is_active: bool


class ExchangeRateCreate(BaseModel):
    base_currency: str = Field(min_length=3, max_length=3)
    quote_currency: str = Field(min_length=3, max_length=3)
    rate: Decimal = Field(gt=0)
    source: str = Field(min_length=2, max_length=160)
    valid_from: date
    valid_to: date
    is_test_data: bool = False

    @model_validator(mode="after")
    def validate_dates_and_pair(self):
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to must be on or after valid_from")
        if self.base_currency.upper() == self.quote_currency.upper():
            raise ValueError("base_currency and quote_currency cannot be identical")
        return self


class ExchangeRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    base_currency: str
    quote_currency: str
    rate: Decimal
    source: str
    valid_from: date
    valid_to: date
    is_active: bool
    is_test_data: bool
    created_at: datetime


class PortCreate(BaseModel):
    unlocode: str = Field(min_length=5, max_length=10)
    name: str = Field(min_length=2, max_length=160)
    city: str = Field(min_length=2, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    country_code: str = Field(min_length=2, max_length=2)
    port_type: str = Field(default="SEA", pattern=r"^(SEA|AIR|ICD)$")


class PortOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    unlocode: str
    name: str
    city: str
    state: str | None = None
    country_code: str
    port_type: str
    is_active: bool


class CarrierCreate(BaseModel):
    scac_code: str | None = Field(default=None, max_length=16)
    name: str = Field(min_length=2, max_length=160)
    carrier_type: str = Field(default="SEA_LINE", pattern=r"^(SEA_LINE|AIRLINE|NVOCC)$")
    website: str | None = None
    tracking_url_template: str | None = None


class CarrierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    scac_code: str | None = None
    name: str
    carrier_type: str
    website: str | None = None
    tracking_url_template: str | None = None
    api_integration_status: str
    is_active: bool


class VendorCreate(BaseModel):
    vendor_code: str = Field(min_length=2, max_length=40)
    legal_name: str = Field(min_length=2, max_length=255)
    vendor_type: str = Field(pattern=r"^(CHA|TRANSPORTER|CFS|CO_LOADER|INSURANCE|SURVEYOR|OTHER)$")
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
    pan: str | None = Field(default=None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    is_test_data: bool = False

    @field_validator("gstin", "pan", mode="before")
    @classmethod
    def _normalize_codes(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip().upper()
            return cleaned or None
        return v


class VendorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    vendor_code: str
    legal_name: str
    vendor_type: str
    gstin: str | None = None
    pan: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    payment_terms_days: int
    currency_code: str
    is_test_data: bool
    is_active: bool
    created_at: datetime


class CargoCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    requires_dg_check: bool
    requires_temp_control: bool
    description: str | None = None


class HSCodeCreate(BaseModel):
    code: str = Field(min_length=4, max_length=16)
    description: str = Field(min_length=3)
    chapter: str = Field(min_length=2, max_length=8)
    export_policy_note: str | None = None
    requires_license: bool = False
    gst_rate_percent: Decimal | None = Field(default=None, ge=0, le=100)


class HSCodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    description: str
    chapter: str
    export_policy_note: str | None = None
    requires_license: bool
    gst_rate_percent: Decimal | None = None
    is_active: bool
