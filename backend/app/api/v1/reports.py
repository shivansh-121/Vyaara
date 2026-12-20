"""Management, operational dashboard, lane, and receivables aging reports."""

from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, get_current_actor, require_permissions
from app.models.crm import Customer
from app.models.customs import CustomsRecord
from app.models.enquiry import Enquiry
from app.models.finance import Expense, Invoice, VendorBill
from app.models.governance import ApprovalRequest
from app.models.master import Port
from app.models.pricing import Quotation
from app.models.shipment import Shipment

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@router.get("/dashboard")
def get_dashboard_summary(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict:
    if actor.is_customer:
        cid = actor.user.customer_id
        if cid is None:
            return {"role_scope": "CUSTOMER", "enquiries": 0, "pending_quotes": 0, "active_shipments": 0, "outstanding_balance": "0.00"}
        enq_count = db.scalar(select(func.count(Enquiry.id)).where(Enquiry.customer_id == cid)) or 0
        pending_q = (
            db.scalar(
                select(func.count(Quotation.id)).where(
                    Quotation.customer_id == cid, Quotation.offer_status == "SENT"
                )
            )
            or 0
        )
        active_shp = (
            db.scalar(
                select(func.count(Shipment.id)).where(
                    Shipment.customer_id == cid, Shipment.status.notin_(["DELIVERED", "CLOSED"])
                )
            )
            or 0
        )
        invoices = list(
            db.scalars(
                select(Invoice).where(
                    Invoice.customer_id == cid,
                    Invoice.status.in_(["ISSUED", "PARTIALLY_PAID"]),
                    Invoice.invoice_type != "CREDIT_NOTE",
                )
            ).all()
        )
        open_bal = sum((Decimal(i.grand_total) - Decimal(i.paid_amount) for i in invoices), Decimal("0.00"))
        return {
            "role_scope": "CUSTOMER",
            "enquiries": enq_count,
            "pending_quotes": pending_q,
            "active_shipments": active_shp,
            "outstanding_balance": str(_q2(open_bal)),
        }

    total_enquiries = db.scalar(select(func.count(Enquiry.id))) or 0
    open_quotations = (
        db.scalar(
            select(func.count(Quotation.id)).where(
                Quotation.offer_status.in_(["DRAFT", "PENDING_APPROVAL", "APPROVED_INTERNAL", "SENT"])
            )
        )
        or 0
    )
    pending_approvals = (
        db.scalar(select(func.count(ApprovalRequest.id)).where(ApprovalRequest.status == "PENDING")) or 0
    )
    active_shipments = (
        db.scalar(select(func.count(Shipment.id)).where(Shipment.status.notin_(["DELIVERED", "CLOSED"]))) or 0
    )
    pending_customs = (
        db.scalar(select(func.count(CustomsRecord.id)).where(CustomsRecord.clearance_status != "CLEARED")) or 0
    )

    invoices = list(
        db.scalars(select(Invoice).where(Invoice.status.notin_(["DRAFT", "CANCELLED"]))).all()
    )
    rev_inr = Decimal("0.00")
    receivables_inr = Decimal("0.00")
    for inv in invoices:
        amt = _q2(Decimal(inv.grand_total) * Decimal(inv.fx_rate_to_inr))
        bal = _q2((Decimal(inv.grand_total) - Decimal(inv.paid_amount)) * Decimal(inv.fx_rate_to_inr))
        if inv.invoice_type == "CREDIT_NOTE":
            rev_inr -= amt
            receivables_inr -= amt
        else:
            rev_inr += amt
            receivables_inr += bal

    bills = list(db.scalars(select(VendorBill)).all())
    expenses = list(db.scalars(select(Expense)).all())
    cost_inr = sum((_q2(Decimal(b.grand_total) * Decimal(b.fx_rate_to_inr)) for b in bills), Decimal("0.00")) + sum(
        (Decimal(e.amount_inr) for e in expenses), Decimal("0.00")
    )

    return {
        "role_scope": actor.primary_role,
        "total_enquiries": total_enquiries,
        "open_quotations": open_quotations,
        "pending_approvals": pending_approvals,
        "active_shipments": active_shipments,
        "pending_customs": pending_customs,
        "net_revenue_inr": str(_q2(rev_inr)),
        "total_cost_inr": str(_q2(cost_inr)),
        "gross_profit_inr": str(_q2(rev_inr - cost_inr)),
        "outstanding_receivables_inr": str(_q2(max(receivables_inr, Decimal("0.00")))),
    }


@router.get("/lane-summary")
def get_lane_summary(
    _actor: AuthenticatedActor = Depends(require_permissions("reports:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    shipments = list(db.scalars(select(Shipment)).all())
    ports = {p.id: p for p in db.scalars(select(Port)).all()}
    summary: dict[tuple, dict] = {}
    for s in shipments:
        key = (s.pol_id, s.pod_id)
        if key not in summary:
            pol = ports.get(s.pol_id)
            pod = ports.get(s.pod_id)
            summary[key] = {
                "pol_code": pol.unlocode if pol else str(s.pol_id),
                "pod_code": pod.unlocode if pod else str(s.pod_id),
                "shipment_count": 0,
                "total_gross_weight_kg": Decimal("0.0000"),
            }
        summary[key]["shipment_count"] += 1
        summary[key]["total_gross_weight_kg"] += Decimal(s.total_gross_weight_kg)

    return [
        {**v, "total_gross_weight_kg": str(v["total_gross_weight_kg"])}
        for v in summary.values()
    ]


@router.get("/customer-aging")
def get_customer_receivables_summary(
    _actor: AuthenticatedActor = Depends(require_permissions("reports:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    customers = {c.id: c for c in db.scalars(select(Customer)).all()}
    invoices = list(
        db.scalars(
            select(Invoice).where(Invoice.status.in_(["ISSUED", "PARTIALLY_PAID"]), Invoice.invoice_type != "CREDIT_NOTE")
        ).all()
    )
    grouped: dict = {}
    for inv in invoices:
        bal_inr = _q2((Decimal(inv.grand_total) - Decimal(inv.paid_amount)) * Decimal(inv.fx_rate_to_inr))
        if inv.customer_id not in grouped:
            cust = customers.get(inv.customer_id)
            grouped[inv.customer_id] = {
                "customer_id": str(inv.customer_id),
                "customer_name": cust.legal_name if cust else "Unknown",
                "open_invoices": 0,
                "outstanding_inr": Decimal("0.00"),
            }
        grouped[inv.customer_id]["open_invoices"] += 1
        grouped[inv.customer_id]["outstanding_inr"] += bal_inr

    return [{**v, "outstanding_inr": str(_q2(v["outstanding_inr"]))} for v in grouped.values()]
