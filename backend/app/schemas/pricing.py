"""Rate cards, deterministic pricing calculation, and quotation Pydantic schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RateComponentCreate(BaseModel):
    charge_code: str = Field(min_length=2, max_length=40)
    charge_name: str = Field(min_length=2, max_length=160)
    category: str = Field(
        pattern=r"^(FREIGHT|ORIGIN|DESTINATION|CUSTOMS|DOCUMENTATION|INLAND|SURCHARGE|PORT)$"
    )
    calc_basis: str = Field(pattern=r"^(PER_CONTAINER|PER_SHIPMENT|PER_KG|PER_CBM|PERCENTAGE)$")
    unit_rate: Decimal = Field(ge=0)
    min_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    currency_code: str = Field(min_length=3, max_length=3)
    tax_rate_percent: Decimal = Field(default=Decimal("0.000"), ge=0, le=100)
    is_estimated: bool = False
    applicable_incoterms: list[str] = Field(
        default_factory=lambda: ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
    )
    mandatory_for_incoterms: list[str] = Field(default_factory=list)
    notes: str | None = None


class RateComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    rate_card_id: uuid.UUID
    charge_code: str
    charge_name: str
    category: str
    calc_basis: str
    unit_rate: Decimal
    min_amount: Decimal
    currency_code: str
    tax_rate_percent: Decimal
    is_estimated: bool
    applicable_incoterms: list[str]
    mandatory_for_incoterms: list[str]
    notes: str | None = None


class RateCardCreate(BaseModel):
    rate_code: str = Field(min_length=3, max_length=48)
    source_type: str = Field(pattern=r"^(CARRIER|VENDOR|PORT_TARIFF|CUSTOMER_CONTRACT)$")
    source_name: str = Field(min_length=2, max_length=160)
    carrier_id: uuid.UUID | None = None
    vendor_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    origin_port_id: uuid.UUID | None = None
    destination_port_id: uuid.UUID | None = None
    transport_mode: str = Field(default="SEA", pattern=r"^(SEA|AIR|ROAD|RAIL)$")
    shipment_type: str = Field(default="FCL", pattern=r"^(FCL|LCL|AIR_CARGO|BULK)$")
    container_type: str | None = Field(default=None, max_length=24)
    currency_code: str = Field(min_length=3, max_length=3)
    valid_from: date
    valid_to: date
    conditions: str | None = None
    is_test_data: bool = False
    components: list[RateComponentCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to must be on or after valid_from")
        return self


class RateCardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    rate_code: str
    source_type: str
    source_name: str
    carrier_id: uuid.UUID | None = None
    vendor_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    origin_port_id: uuid.UUID | None = None
    destination_port_id: uuid.UUID | None = None
    transport_mode: str
    shipment_type: str
    container_type: str | None = None
    currency_code: str
    valid_from: date
    valid_to: date
    conditions: str | None = None
    is_active: bool
    is_test_data: bool
    created_at: datetime
    components: list[RateComponentOut] = []


class QuotationGenerateRequest(BaseModel):
    enquiry_id: uuid.UUID
    origin_port_id: uuid.UUID
    destination_port_id: uuid.UUID
    quote_currency: str = Field(default="INR", min_length=3, max_length=3)
    markup_percent: Decimal = Field(default=Decimal("10.00"), ge=0, le=500)
    pricing_date: date | None = None
    valid_until: date
    rate_card_ids: list[uuid.UUID] | None = None
    payment_terms: str | None = None
    excluded_services: list[str] = Field(default_factory=list)
    conditions: str | None = None
    allow_incomplete_draft: bool = False


class QuotationItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version_no: int
    rate_component_id: uuid.UUID | None = None
    charge_code: str
    description: str
    category: str
    inclusion_status: str
    source_reference: str
    source_currency: str
    quantity: Decimal
    unit_rate: Decimal
    fx_rate: Decimal
    cost_amount: Decimal | None = None
    markup_amount: Decimal | None = None
    sell_amount: Decimal
    tax_rate_percent: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    rate_valid_until: date | None = None


class QuotationVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version_no: int
    calculation_engine_version: str
    rounding_mode: str
    snapshot_payload: dict
    missing_components: list
    created_at: datetime


class QuotationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    quotation_number: str
    enquiry_id: uuid.UUID
    customer_id: uuid.UUID
    origin_port_id: uuid.UUID
    destination_port_id: uuid.UUID
    transport_mode: str
    shipment_type: str
    incoterm: str
    currency_code: str
    fx_rate_used: Decimal
    freight_subtotal: Decimal
    origin_subtotal: Decimal
    destination_subtotal: Decimal
    other_subtotal: Decimal
    markup_amount: Decimal | None = None
    tax_total: Decimal
    grand_total: Decimal
    completeness_status: str
    offer_status: str
    is_confirmed_offer: bool
    valid_until: date
    payment_terms: str | None = None
    included_services: list[str]
    excluded_services: list[str]
    conditions: str | None = None
    current_version: int
    accepted_at: datetime | None = None
    is_test_data: bool
    created_at: datetime
    items: list[QuotationItemOut] = []
    versions: list[QuotationVersionOut] = []


class QuotationCustomerDecision(BaseModel):
    decision: str = Field(pattern=r"^(ACCEPTED|REJECTED)$")
    notes: str | None = None


class QuotationRevisionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
