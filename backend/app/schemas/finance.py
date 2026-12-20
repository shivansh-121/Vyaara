"""Finance, invoicing, vendor bills, expenses, payments, and profitability schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class InvoiceItemCreate(BaseModel):
    description: str = Field(min_length=2, max_length=255)
    sac_code: str | None = Field(default=None, max_length=16)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    tax_rate_percent: Decimal = Field(default=Decimal("0.000"), ge=0, le=100)


class InvoiceCreate(BaseModel):
    shipment_id: uuid.UUID
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    fx_rate_to_inr: Decimal = Field(default=Decimal("1.000000"), gt=0)
    tax_regime: str = Field(
        default="INTER_STATE_IGST",
        pattern=r"^(INTRA_STATE_CGST_SGST|INTER_STATE_IGST|EXPORT_LUT_ZERO_RATED)$",
    )
    place_of_supply_state: str | None = Field(default=None, max_length=80)
    lut_number: str | None = Field(default=None, max_length=64)
    issue_date: date
    due_date: date
    idempotency_key: str | None = Field(default=None, max_length=128)
    notes: str | None = None
    items: list[InvoiceItemCreate] = Field(min_length=1)


class InvoiceAdjustmentCreate(BaseModel):
    adjustment_type: str = Field(pattern=r"^(CREDIT_NOTE|DEBIT_NOTE)$")
    issue_date: date
    due_date: date
    reason: str = Field(min_length=3)
    items: list[InvoiceItemCreate] = Field(min_length=1)


class InvoiceItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    description: str
    sac_code: str | None = None
    quantity: Decimal
    unit_price: Decimal
    tax_rate_percent: Decimal
    cgst_rate_percent: Decimal
    cgst_amount: Decimal
    sgst_rate_percent: Decimal
    sgst_amount: Decimal
    igst_rate_percent: Decimal
    igst_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_number: str
    invoice_type: str
    parent_invoice_id: uuid.UUID | None = None
    shipment_id: uuid.UUID
    customer_id: uuid.UUID
    currency_code: str
    fx_rate_to_inr: Decimal
    tax_regime: str
    place_of_supply_state: str | None = None
    lut_number: str | None = None
    cgst_total: Decimal
    sgst_total: Decimal
    igst_total: Decimal
    subtotal: Decimal
    tax_total: Decimal
    grand_total: Decimal
    paid_amount: Decimal
    status: str
    issue_date: date
    due_date: date
    issued_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    items: list[InvoiceItemOut] = []


class VendorBillCreate(BaseModel):
    bill_number: str = Field(min_length=2, max_length=64)
    vendor_id: uuid.UUID
    shipment_id: uuid.UUID
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    fx_rate_to_inr: Decimal = Field(default=Decimal("1.000000"), gt=0)
    subtotal: Decimal = Field(ge=0)
    tax_total: Decimal = Field(default=Decimal("0.00"), ge=0)
    bill_date: date
    due_date: date


class VendorBillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    bill_number: str
    vendor_id: uuid.UUID
    shipment_id: uuid.UUID
    currency_code: str
    fx_rate_to_inr: Decimal
    subtotal: Decimal
    tax_total: Decimal
    grand_total: Decimal
    paid_amount: Decimal
    status: str
    bill_date: date
    due_date: date
    created_at: datetime


class ExpenseCreate(BaseModel):
    shipment_id: uuid.UUID | None = None
    vendor_id: uuid.UUID | None = None
    category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=3)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    fx_rate_to_inr: Decimal = Field(default=Decimal("1.000000"), gt=0)
    amount: Decimal = Field(gt=0)
    incurred_date: date


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shipment_id: uuid.UUID | None = None
    vendor_id: uuid.UUID | None = None
    category: str
    description: str
    currency_code: str
    fx_rate_to_inr: Decimal
    amount: Decimal
    amount_inr: Decimal
    incurred_date: date
    status: str
    created_at: datetime


class PaymentCreate(BaseModel):
    direction: str = Field(pattern=r"^(INBOUND_RECEIPT|OUTBOUND_PAYOUT)$")
    invoice_id: uuid.UUID | None = None
    vendor_bill_id: uuid.UUID | None = None
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    amount: Decimal = Field(gt=0)
    fx_rate_to_inr: Decimal = Field(default=Decimal("1.000000"), gt=0)
    payment_method: str = Field(pattern=r"^(NEFT|RTGS|IMPS|SWIFT_WIRE|UPI|CHEQUE|OTHER)$")
    payment_date: date
    bank_reference: str | None = Field(default=None, max_length=120)


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    payment_reference: str
    direction: str
    customer_id: uuid.UUID | None = None
    vendor_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    vendor_bill_id: uuid.UUID | None = None
    currency_code: str
    amount: Decimal
    fx_rate_to_inr: Decimal
    payment_method: str
    payment_date: date
    bank_reference: str | None = None
    status: str
    created_at: datetime


class ShipmentProfitabilityOut(BaseModel):
    shipment_id: uuid.UUID
    shipment_reference: str
    invoiced_revenue_inr: Decimal
    credit_notes_inr: Decimal
    debit_notes_inr: Decimal
    net_revenue_inr: Decimal
    vendor_bills_inr: Decimal
    direct_expenses_inr: Decimal
    total_cost_inr: Decimal
    gross_profit_inr: Decimal
    margin_percent: Decimal
    customer_outstanding_inr: Decimal


class PaymentProofOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_id: uuid.UUID
    customer_id: uuid.UUID
    utr_reference: str
    payment_method: str
    amount: Decimal
    currency_code: str
    payment_date: date
    receipt_file_name: str | None = None
    notes: str | None = None
    status: str
    rejection_reason: str | None = None
    created_at: datetime


class PaymentProofDecision(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|REJECTED)$")
    fx_rate_to_inr: Decimal = Field(default=Decimal("1.000000"), gt=0)
    rejection_reason: str | None = None
