"""Deterministic Decimal finance, invoicing, credit/debit notes, vendor bills, expenses, payments, and P&L."""

import csv
import io
import uuid
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.notifications import notify_customer_users, notify_roles
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.crm import Customer
from app.models.finance import Expense, Invoice, InvoiceItem, Payment, PaymentProof, VendorBill
from app.models.master import Company, Vendor
from app.models.shipment import Shipment
from app.schemas.finance import (
    ExpenseCreate,
    ExpenseOut,
    InvoiceAdjustmentCreate,
    InvoiceCreate,
    InvoiceOut,
    PaymentCreate,
    PaymentOut,
    PaymentProofDecision,
    PaymentProofOut,
    ShipmentProfitabilityOut,
    VendorBillCreate,
    VendorBillOut,
)
from app.services.pdf_service import generate_invoice_pdf

router = APIRouter(prefix="/finance", tags=["Finance & Accounting"])


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _load_invoice(db: Session, invoice_id: uuid.UUID) -> Invoice:
    inv = db.scalar(select(Invoice).options(selectinload(Invoice.items)).where(Invoice.id == invoice_id))
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    return inv


def _build_invoice_lines(
    items_in,
    *,
    tax_regime: str = "INTER_STATE_IGST",
) -> tuple[list[InvoiceItem], Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    orm_items: list[InvoiceItem] = []
    subtotal = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    grand_total = Decimal("0.00")
    for it in items_in:
        base = _q2(Decimal(it.quantity) * Decimal(it.unit_price))
        effective_rate = Decimal("0.000") if tax_regime == "EXPORT_LUT_ZERO_RATED" else Decimal(it.tax_rate_percent)
        if tax_regime == "INTRA_STATE_CGST_SGST":
            cgst_rate = (effective_rate / Decimal("2")).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            sgst_rate = (effective_rate - cgst_rate).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            igst_rate = Decimal("0.000")
            cgst_amt = _q2(base * cgst_rate / Decimal("100"))
            sgst_amt = _q2(base * sgst_rate / Decimal("100"))
            igst_amt = Decimal("0.00")
            tax = cgst_amt + sgst_amt
        elif tax_regime == "EXPORT_LUT_ZERO_RATED":
            cgst_rate = Decimal("0.000")
            sgst_rate = Decimal("0.000")
            igst_rate = Decimal("0.000")
            cgst_amt = Decimal("0.00")
            sgst_amt = Decimal("0.00")
            igst_amt = Decimal("0.00")
            tax = Decimal("0.00")
        else:
            cgst_rate = Decimal("0.000")
            sgst_rate = Decimal("0.000")
            igst_rate = effective_rate
            cgst_amt = Decimal("0.00")
            sgst_amt = Decimal("0.00")
            igst_amt = _q2(base * effective_rate / Decimal("100"))
            tax = igst_amt

        line_total = base + tax
        subtotal += base
        cgst_total += cgst_amt
        sgst_total += sgst_amt
        igst_total += igst_amt
        tax_total += tax
        grand_total += line_total
        orm_items.append(
            InvoiceItem(
                description=it.description.strip(),
                sac_code=it.sac_code,
                quantity=Decimal(it.quantity),
                unit_price=Decimal(it.unit_price),
                tax_rate_percent=effective_rate,
                cgst_rate_percent=cgst_rate,
                cgst_amount=cgst_amt,
                sgst_rate_percent=sgst_rate,
                sgst_amount=sgst_amt,
                igst_rate_percent=igst_rate,
                igst_amount=igst_amt,
                tax_amount=tax,
                line_total=line_total,
            )
        )
    return orm_items, subtotal, cgst_total, sgst_total, igst_total, tax_total, grand_total


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    shipment_id: uuid.UUID | None = None,
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    stmt = select(Invoice).options(selectinload(Invoice.items)).order_by(Invoice.created_at.desc())
    if shipment_id:
        stmt = stmt.where(Invoice.shipment_id == shipment_id)
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Invoice.customer_id == actor.user.customer_id, Invoice.status != "DRAFT")
    if status_filter:
        stmt = stmt.where(Invoice.status == status_filter.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Invoice.invoice_number.ilike(pattern))
    return list(db.scalars(stmt.offset(offset).limit(limit)).all())


@router.get("/invoices/export/gstr1.csv")
def export_gstr1_csv(
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
):
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="GSTR-1 export is restricted to staff.")

    invoices = list(
        db.scalars(select(Invoice).where(Invoice.status != "DRAFT").order_by(Invoice.issue_date.desc())).all()
    )
    customers = {c.id: c for c in db.scalars(select(Customer)).all()}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Invoice Number",
            "Invoice Type",
            "Issue Date",
            "Customer Name",
            "Customer GSTIN",
            "Place of Supply",
            "Tax Regime",
            "LUT Number",
            "Currency",
            "Subtotal",
            "CGST Total",
            "SGST Total",
            "IGST Total",
            "Tax Total",
            "Grand Total",
            "Paid Amount",
            "Status",
        ]
    )
    for inv in invoices:
        cust = customers.get(inv.customer_id)
        writer.writerow(
            [
                inv.invoice_number,
                inv.invoice_type,
                str(inv.issue_date),
                cust.legal_name if cust else "",
                cust.gstin or "" if cust else "",
                inv.place_of_supply_state or "",
                inv.tax_regime,
                inv.lut_number or "",
                inv.currency_code,
                str(inv.subtotal),
                str(inv.cgst_total),
                str(inv.sgst_total),
                str(inv.igst_total),
                str(inv.tax_total),
                str(inv.grand_total),
                str(inv.paid_amount),
                inv.status,
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="vyaara_gstr1_invoices.csv"'},
    )


@router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice_draft(
    payload: InvoiceCreate,
    actor: AuthenticatedActor = Depends(require_permissions("finance:write")),
    db: Session = Depends(get_db),
) -> Invoice:
    if payload.idempotency_key:
        existing = db.scalar(
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.idempotency_key == payload.idempotency_key)
        )
        if existing is not None:
            return existing

    shipment = db.get(Shipment, payload.shipment_id)
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    company = db.scalars(select(Company).with_for_update()).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Company settings not initialized.")
    seq = company.invoice_next_seq
    company.invoice_next_seq += 1
    inv_num = f"{company.invoice_prefix}{seq:06d}"

    orm_items, subtotal, cgst_total, sgst_total, igst_total, tax_total, grand_total = _build_invoice_lines(
        payload.items, tax_regime=payload.tax_regime
    )
    inv = Invoice(
        invoice_number=inv_num,
        invoice_type="CUSTOMER_INVOICE",
        shipment_id=shipment.id,
        customer_id=shipment.customer_id,
        currency_code=payload.currency_code.upper(),
        fx_rate_to_inr=payload.fx_rate_to_inr,
        tax_regime=payload.tax_regime,
        place_of_supply_state=payload.place_of_supply_state,
        lut_number=payload.lut_number,
        cgst_total=cgst_total,
        sgst_total=sgst_total,
        igst_total=igst_total,
        subtotal=subtotal,
        tax_total=tax_total,
        grand_total=grand_total,
        paid_amount=Decimal("0.00"),
        status="DRAFT",
        idempotency_key=payload.idempotency_key,
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        notes=payload.notes,
        items=orm_items,
    )
    db.add(inv)
    db.flush()

    record_audit_log(
        db,
        action="INVOICE_DRAFT_CREATED",
        entity_type="invoice",
        entity_id=inv.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"invoice_number": inv_num, "grand_total": grand_total, "currency": inv.currency_code},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_invoice(db, inv.id)


@router.post("/invoices/{invoice_id}/issue", response_model=InvoiceOut)
def issue_invoice(
    invoice_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("finance:issue_invoice")),
    db: Session = Depends(get_db),
) -> Invoice:
    inv = _load_invoice(db, invoice_id)
    if inv.status != "DRAFT":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Invoice already in status {inv.status}.")

    inv.status = "ISSUED"
    inv.issued_by = actor.user.id
    inv.issued_at = datetime.now(UTC)

    notify_customer_users(
        db,
        customer_id=inv.customer_id,
        title=f"Invoice Issued: {inv.invoice_number}",
        body=f"Amount: {inv.grand_total} {inv.currency_code} | Due: {inv.due_date}",
        entity_type="invoice",
        entity_id=inv.id,
    )
    record_audit_log(
        db,
        action="INVOICE_ISSUED",
        entity_type="invoice",
        entity_id=inv.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"invoice_number": inv.invoice_number, "grand_total": inv.grand_total},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_invoice(db, inv.id)


@router.post("/invoices/{invoice_id}/adjust", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def adjust_issued_invoice(
    invoice_id: uuid.UUID,
    payload: InvoiceAdjustmentCreate,
    actor: AuthenticatedActor = Depends(require_permissions("finance:adjust")),
    db: Session = Depends(get_db),
) -> Invoice:
    parent = _load_invoice(db, invoice_id)
    if parent.status not in {"ISSUED", "PARTIALLY_PAID", "PAID"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Credit/Debit notes can only adjust issued invoices.",
        )

    company = db.scalars(select(Company).with_for_update()).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Company settings not initialized.")
    seq = company.invoice_next_seq
    company.invoice_next_seq += 1
    prefix = "CN-" if payload.adjustment_type == "CREDIT_NOTE" else "DN-"
    note_num = f"{prefix}{seq:06d}"

    orm_items, subtotal, cgst_total, sgst_total, igst_total, tax_total, grand_total = _build_invoice_lines(
        payload.items, tax_regime=parent.tax_regime
    )
    if payload.adjustment_type == "CREDIT_NOTE" and grand_total > parent.grand_total:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Credit note amount cannot exceed original invoice grand total.",
        )

    note = Invoice(
        invoice_number=note_num,
        invoice_type=payload.adjustment_type,
        parent_invoice_id=parent.id,
        shipment_id=parent.shipment_id,
        customer_id=parent.customer_id,
        currency_code=parent.currency_code,
        fx_rate_to_inr=parent.fx_rate_to_inr,
        tax_regime=parent.tax_regime,
        place_of_supply_state=parent.place_of_supply_state,
        lut_number=parent.lut_number,
        cgst_total=cgst_total,
        sgst_total=sgst_total,
        igst_total=igst_total,
        subtotal=subtotal,
        tax_total=tax_total,
        grand_total=grand_total,
        paid_amount=Decimal("0.00"),
        status="ISSUED",
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        issued_by=actor.user.id,
        issued_at=datetime.now(UTC),
        notes=payload.reason,
        items=orm_items,
    )
    db.add(note)
    db.flush()

    record_audit_log(
        db,
        action=f"{payload.adjustment_type}_ISSUED",
        entity_type="invoice",
        entity_id=note.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"parent_invoice_id": parent.id, "note_number": note_num, "amount": grand_total, "reason": payload.reason},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_invoice(db, note.id)


@router.get("/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
):
    inv = _load_invoice(db, invoice_id)
    actor.ensure_customer_access(inv.customer_id)
    if actor.is_customer and inv.status == "DRAFT":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft invoices are not customer-visible.")
    company = db.scalars(select(Company)).first()
    customer = db.get(Customer, inv.customer_id)
    shipment = db.get(Shipment, inv.shipment_id)
    if not company or not customer or not shipment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related invoice entities missing.")
    pdf_bytes = generate_invoice_pdf(invoice=inv, company=company, customer=customer, shipment=shipment)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv.invoice_number}.pdf"'},
    )


@router.get("/vendor-bills", response_model=list[VendorBillOut])
def list_vendor_bills(
    shipment_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> list[VendorBill]:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Vendor bills are restricted to internal staff.")
    stmt = select(VendorBill).order_by(VendorBill.created_at.desc())
    if shipment_id:
        stmt = stmt.where(VendorBill.shipment_id == shipment_id)
    return list(db.scalars(stmt).all())


@router.post("/vendor-bills", response_model=VendorBillOut, status_code=status.HTTP_201_CREATED)
def create_vendor_bill(
    payload: VendorBillCreate,
    actor: AuthenticatedActor = Depends(require_permissions("finance:write")),
    db: Session = Depends(get_db),
) -> VendorBill:
    if db.get(Vendor, payload.vendor_id) is None or db.get(Shipment, payload.shipment_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor or shipment not found.")
    if db.scalar(
        select(VendorBill).where(VendorBill.vendor_id == payload.vendor_id, VendorBill.bill_number == payload.bill_number)
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate vendor bill number for vendor.")

    grand = _q2(payload.subtotal + payload.tax_total)
    bill = VendorBill(
        bill_number=payload.bill_number.strip(),
        vendor_id=payload.vendor_id,
        shipment_id=payload.shipment_id,
        currency_code=payload.currency_code.upper(),
        fx_rate_to_inr=payload.fx_rate_to_inr,
        subtotal=_q2(payload.subtotal),
        tax_total=_q2(payload.tax_total),
        grand_total=grand,
        paid_amount=Decimal("0.00"),
        status="POSTED",
        bill_date=payload.bill_date,
        due_date=payload.due_date,
        created_by=actor.user.id,
    )
    db.add(bill)
    db.flush()
    record_audit_log(
        db,
        action="VENDOR_BILL_POSTED",
        entity_type="vendor_bill",
        entity_id=bill.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"bill_number": bill.bill_number, "grand_total": grand},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(bill)
    return bill


@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    shipment_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> list[Expense]:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Expenses are restricted to internal staff.")
    stmt = select(Expense).order_by(Expense.created_at.desc())
    if shipment_id:
        stmt = stmt.where(Expense.shipment_id == shipment_id)
    return list(db.scalars(stmt).all())


@router.post("/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    actor: AuthenticatedActor = Depends(require_permissions("finance:write")),
    db: Session = Depends(get_db),
) -> Expense:
    amount_q = _q2(payload.amount)
    amount_inr = _q2(amount_q * payload.fx_rate_to_inr)
    exp = Expense(
        shipment_id=payload.shipment_id,
        vendor_id=payload.vendor_id,
        category=payload.category.strip(),
        description=payload.description.strip(),
        currency_code=payload.currency_code.upper(),
        fx_rate_to_inr=payload.fx_rate_to_inr,
        amount=amount_q,
        amount_inr=amount_inr,
        incurred_date=payload.incurred_date,
        status="RECORDED",
        created_by=actor.user.id,
    )
    db.add(exp)
    db.flush()
    record_audit_log(
        db,
        action="EXPENSE_RECORDED",
        entity_type="expense",
        entity_id=exp.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"category": exp.category, "amount_inr": amount_inr},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(exp)
    return exp


@router.get("/payments", response_model=list[PaymentOut])
def list_payments(
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> list[Payment]:
    stmt = select(Payment).order_by(Payment.created_at.desc())
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Payment.customer_id == actor.user.customer_id)
    return list(db.scalars(stmt).all())


@router.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: PaymentCreate,
    actor: AuthenticatedActor = Depends(require_permissions("finance:write")),
    db: Session = Depends(get_db),
) -> Payment:
    amt = _q2(payload.amount)
    customer_id = None
    vendor_id = None

    if payload.direction == "INBOUND_RECEIPT":
        if payload.invoice_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invoice_id required for receipt.")
        inv = db.scalar(select(Invoice).where(Invoice.id == payload.invoice_id).with_for_update())
        if inv is None or inv.status in {"DRAFT", "CANCELLED"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invoice must be issued before receiving payment.")
        open_bal = Decimal(inv.grand_total) - Decimal(inv.paid_amount)
        if amt > open_bal:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Payment {amt} exceeds open invoice balance {open_bal}.",
            )
        inv.paid_amount = Decimal(inv.paid_amount) + amt
        inv.status = "PAID" if inv.paid_amount >= Decimal(inv.grand_total) else "PARTIALLY_PAID"
        customer_id = inv.customer_id
    else:
        if payload.vendor_bill_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="vendor_bill_id required for payout.")
        bill = db.scalar(select(VendorBill).where(VendorBill.id == payload.vendor_bill_id).with_for_update())
        if bill is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor bill not found.")
        open_bal = Decimal(bill.grand_total) - Decimal(bill.paid_amount)
        if amt > open_bal:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Payout {amt} exceeds open vendor bill balance {open_bal}.",
            )
        bill.paid_amount = Decimal(bill.paid_amount) + amt
        bill.status = "PAID" if bill.paid_amount >= Decimal(bill.grand_total) else "PARTIALLY_PAID"
        vendor_id = bill.vendor_id

    pay = Payment(
        payment_reference=f"PAY-{uuid.uuid4().hex[:10].upper()}",
        direction=payload.direction,
        customer_id=customer_id,
        vendor_id=vendor_id,
        invoice_id=payload.invoice_id,
        vendor_bill_id=payload.vendor_bill_id,
        currency_code=payload.currency_code.upper(),
        amount=amt,
        fx_rate_to_inr=payload.fx_rate_to_inr,
        payment_method=payload.payment_method,
        payment_date=payload.payment_date,
        bank_reference=payload.bank_reference,
        status="RECONCILED",
        recorded_by=actor.user.id,
    )
    db.add(pay)
    db.flush()

    record_audit_log(
        db,
        action="PAYMENT_RECORDED",
        entity_type="payment",
        entity_id=pay.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"reference": pay.payment_reference, "direction": pay.direction, "amount": amt},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(pay)
    return pay


@router.get("/shipments/{shipment_id}/profitability", response_model=ShipmentProfitabilityOut)
def get_shipment_profitability(
    shipment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> ShipmentProfitabilityOut:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Internal profitability is restricted to staff.")
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    invoices = list(
        db.scalars(select(Invoice).where(Invoice.shipment_id == shipment_id, Invoice.status != "CANCELLED")).all()
    )
    bills = list(db.scalars(select(VendorBill).where(VendorBill.shipment_id == shipment_id)).all())
    expenses = list(db.scalars(select(Expense).where(Expense.shipment_id == shipment_id)).all())

    invoiced_rev = Decimal("0.00")
    credit_notes = Decimal("0.00")
    debit_notes = Decimal("0.00")
    outstanding_inr = Decimal("0.00")

    for inv in invoices:
        if inv.status == "DRAFT":
            continue
        amt_inr = _q2(Decimal(inv.grand_total) * Decimal(inv.fx_rate_to_inr))
        bal_inr = _q2((Decimal(inv.grand_total) - Decimal(inv.paid_amount)) * Decimal(inv.fx_rate_to_inr))
        if inv.invoice_type == "CUSTOMER_INVOICE":
            invoiced_rev += amt_inr
            outstanding_inr += bal_inr
        elif inv.invoice_type == "CREDIT_NOTE":
            credit_notes += amt_inr
            outstanding_inr -= amt_inr
        elif inv.invoice_type == "DEBIT_NOTE":
            debit_notes += amt_inr
            outstanding_inr += bal_inr

    net_rev = invoiced_rev - credit_notes + debit_notes
    vendor_cost = sum((_q2(Decimal(b.grand_total) * Decimal(b.fx_rate_to_inr)) for b in bills), Decimal("0.00"))
    expense_cost = sum((Decimal(e.amount_inr) for e in expenses), Decimal("0.00"))
    total_cost = vendor_cost + expense_cost
    gross_profit = net_rev - total_cost
    margin = (
        ((gross_profit / net_rev) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if net_rev > 0
        else Decimal("0.00")
    )

    return ShipmentProfitabilityOut(
        shipment_id=shipment.id,
        shipment_reference=shipment.shipment_reference,
        invoiced_revenue_inr=invoiced_rev,
        credit_notes_inr=credit_notes,
        debit_notes_inr=debit_notes,
        net_revenue_inr=net_rev,
        vendor_bills_inr=vendor_cost,
        direct_expenses_inr=expense_cost,
        total_cost_inr=total_cost,
        gross_profit_inr=gross_profit,
        margin_percent=margin,
        customer_outstanding_inr=max(outstanding_inr, Decimal("0.00")),
    )


@router.get("/payment-proofs", response_model=list[PaymentProofOut])
def list_payment_proofs(
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> list[PaymentProof]:
    stmt = select(PaymentProof).order_by(PaymentProof.created_at.desc())
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(PaymentProof.customer_id == actor.user.customer_id)
    return list(db.scalars(stmt).all())


@router.post("/invoices/{invoice_id}/payment-proof", response_model=PaymentProofOut, status_code=status.HTTP_201_CREATED)
async def submit_payment_proof(
    invoice_id: uuid.UUID,
    utr_reference: str = Form(..., min_length=3, max_length=120),
    payment_method: str = Form(..., pattern=r"^(NEFT|RTGS|IMPS|SWIFT_WIRE|UPI|CHEQUE|OTHER)$"),
    amount: Decimal = Form(...),
    payment_date: date = Form(...),
    notes: str | None = Form(None),
    file: UploadFile | None = File(None),
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
) -> PaymentProof:
    inv = _load_invoice(db, invoice_id)
    actor.ensure_customer_access(inv.customer_id)
    if inv.status in {"DRAFT", "CANCELLED", "PAID"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot submit payment proof for invoice in status {inv.status}.",
        )
    amt_q = _q2(Decimal(amount))
    if amt_q <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Amount must be greater than zero.")

    receipt_key = None
    receipt_name = None
    if file is not None and file.filename:
        content = await file.read()
        try:
            stored = StorageService().put_bytes(
                namespace=f"finance/payment-proofs/{inv.id}",
                filename=file.filename,
                content=content,
            )
            receipt_key = stored.object_key
            receipt_name = stored.sanitized_filename
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    proof = PaymentProof(
        invoice_id=inv.id,
        customer_id=inv.customer_id,
        submitted_by=actor.user.id,
        utr_reference=utr_reference.strip(),
        payment_method=payment_method,
        amount=amt_q,
        currency_code=inv.currency_code,
        payment_date=payment_date,
        receipt_object_key=receipt_key,
        receipt_file_name=receipt_name,
        notes=notes,
        status="PENDING_VERIFICATION",
    )
    db.add(proof)
    db.flush()

    notify_roles(
        db,
        role_codes=["ACCOUNTS_EXEC", "COMPANY_ADMIN"],
        title=f"Remittance Proof Submitted: {inv.invoice_number}",
        body=f"UTR {proof.utr_reference} for {amt_q} {inv.currency_code} awaiting Accounts verification.",
        entity_type="invoice",
        entity_id=inv.id,
    )
    record_audit_log(
        db,
        action="PAYMENT_PROOF_SUBMITTED",
        entity_type="payment_proof",
        entity_id=proof.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"invoice_id": inv.id, "utr": proof.utr_reference, "amount": amt_q},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(proof)
    return proof


@router.get("/payment-proofs/{proof_id}/download")
def download_payment_proof_receipt(
    proof_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("finance:read")),
    db: Session = Depends(get_db),
):
    proof = db.get(PaymentProof, proof_id)
    if proof is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment proof not found.")
    actor.ensure_customer_access(proof.customer_id)
    if not proof.receipt_object_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No receipt attachment on this proof.")
    data = StorageService().get_bytes(proof.receipt_object_key)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{proof.receipt_file_name or "receipt.bin"}"'},
    )


@router.post("/payment-proofs/{proof_id}/decide", response_model=PaymentProofOut)
def decide_payment_proof(
    proof_id: uuid.UUID,
    payload: PaymentProofDecision,
    actor: AuthenticatedActor = Depends(require_permissions("finance:write")),
    db: Session = Depends(get_db),
) -> PaymentProof:
    proof = db.scalar(select(PaymentProof).where(PaymentProof.id == proof_id).with_for_update())
    if proof is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment proof not found.")
    if proof.status != "PENDING_VERIFICATION":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Payment proof already {proof.status}.")

    now = datetime.now(UTC)
    proof.status = payload.decision
    proof.verified_by = actor.user.id
    proof.verified_at = now
    proof.rejection_reason = payload.rejection_reason

    inv = db.scalar(select(Invoice).where(Invoice.id == proof.invoice_id).with_for_update())
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related invoice not found.")

    if payload.decision == "APPROVED":
        amt = _q2(Decimal(proof.amount))
        open_bal = Decimal(inv.grand_total) - Decimal(inv.paid_amount)
        if amt > open_bal:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Proof amount {amt} exceeds open invoice balance {open_bal}.",
            )
        inv.paid_amount = Decimal(inv.paid_amount) + amt
        inv.status = "PAID" if inv.paid_amount >= Decimal(inv.grand_total) else "PARTIALLY_PAID"
        pay = Payment(
            payment_reference=f"PAY-{uuid.uuid4().hex[:10].upper()}",
            direction="INBOUND_RECEIPT",
            customer_id=inv.customer_id,
            invoice_id=inv.id,
            currency_code=proof.currency_code,
            amount=amt,
            fx_rate_to_inr=payload.fx_rate_to_inr,
            payment_method=proof.payment_method,
            payment_date=proof.payment_date,
            bank_reference=proof.utr_reference,
            status="RECONCILED",
            recorded_by=actor.user.id,
        )
        db.add(pay)

    notify_customer_users(
        db,
        customer_id=proof.customer_id,
        title=f"Payment Proof {payload.decision}: {inv.invoice_number}",
        body=(
            f"UTR {proof.utr_reference} ({proof.amount} {proof.currency_code}) has been {payload.decision.lower()}."
            + (f" Reason: {payload.rejection_reason}" if payload.rejection_reason else "")
        ),
        entity_type="invoice",
        entity_id=inv.id,
    )
    record_audit_log(
        db,
        action=f"PAYMENT_PROOF_{payload.decision}",
        entity_type="payment_proof",
        entity_id=proof.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"status": proof.status, "invoice_id": inv.id, "utr": proof.utr_reference},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(proof)
    return proof
