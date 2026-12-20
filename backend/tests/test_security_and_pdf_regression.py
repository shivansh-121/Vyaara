"""Regression tests for RBAC internal cost redaction, approval synchronization, and PDF XML escaping."""

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers, create_test_user
from tests.test_phase2_3_crm_enquiries_pricing import _setup_master_lane


def test_customer_redaction_internal_endpoints_approval_sync_and_xml_pdf(client: TestClient, db_session: Session):
    create_test_user(db_session, email="admin@vyaara.example.com", full_name="Admin", role_code="COMPANY_ADMIN")
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    create_test_user(db_session, email="ops@vyaara.example.com", full_name="Ops", role_code="OPERATIONS_MANAGER")

    admin_h = auth_headers(client, "admin@vyaara.example.com")
    sales_h = auth_headers(client, "sales@vyaara.example.com")
    ops_h = auth_headers(client, "ops@vyaara.example.com")

    # Configure company with special XML characters (&, <, >) and 15% min margin threshold
    client.put(
        "/api/v1/settings/company",
        json={
            "legal_name": "M/s Surat Freight & Logistics <India> Pvt Ltd",
            "registered_address": "101 Ring Road & Textile Hub, Surat",
            "city": "Surat",
            "state": "Gujarat",
            "country_code": "IN",
            "min_margin_percent": "15.000",
            "approval_amount_threshold": "500000.00",
        },
        headers=admin_h,
    )

    pol_id, pod_id, carrier_id = _setup_master_lane(client, admin_h)
    cust = client.post(
        "/api/v1/customers",
        json={"customer_code": "CUST-XML", "legal_name": "A & B Dyeing <Surat> LLP", "iec_code": "0512345678"},
        headers=sales_h,
    ).json()
    client.post(
        "/api/v1/users",
        json={
            "email": "cust@ab.example.com",
            "full_name": "A & B User",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": cust["id"],
        },
        headers=admin_h,
    )
    cust_h = auth_headers(client, "cust@ab.example.com")

    today = date.today()
    client.post(
        "/api/v1/rates",
        json={
            "rate_code": "MAEU-XML-TEST",
            "source_type": "CARRIER",
            "source_name": "Maersk & Co.",
            "carrier_id": carrier_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "currency_code": "USD",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=15)),
            "components": [
                {"charge_code": "OFT", "charge_name": "Ocean Freight", "category": "FREIGHT", "calc_basis": "PER_CONTAINER", "unit_rate": "500.00", "currency_code": "USD"},
                {"charge_code": "OTHC", "charge_name": "Origin THC", "category": "ORIGIN", "calc_basis": "PER_CONTAINER", "unit_rate": "9000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
                {"charge_code": "DOC", "charge_name": "Documentation", "category": "DOCUMENTATION", "calc_basis": "PER_SHIPMENT", "unit_rate": "3000.00", "currency_code": "INR"},
                {"charge_code": "CUS", "charge_name": "Customs", "category": "CUSTOMS", "calc_basis": "PER_SHIPMENT", "unit_rate": "4000.00", "currency_code": "INR"},
            ],
        },
        headers=sales_h,
    )

    enq = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "A & B Dyeing <Surat> LLP",
            "consignee_name": "Dubai Textiles & Co.",
            "origin_city": "Surat",
            "origin_port_id": pol_id,
            "destination_city": "Dubai",
            "destination_port_id": pod_id,
            "cargo_description": "Cotton & Polyester <Dyed>",
            "package_count": 20,
            "gross_weight_kg": "12000.00",
            "net_weight_kg": "11000.00",
            "container_type": "20GP",
            "container_count": 1,
            "incoterm": "CFR",
        },
        headers=cust_h,
    ).json()

    # 10% markup triggers margin approval since min_margin_percent=15%
    q = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enq["id"],
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=10)),
            "conditions": "Subject to carrier space & equipment <FCL>",
        },
        headers=sales_h,
    ).json()
    assert q["offer_status"] == "PENDING_APPROVAL"

    # Customer cannot access internal finance/approval endpoints or unreleased quotes
    assert client.get("/api/v1/finance/vendor-bills", headers=cust_h).status_code == 403
    assert client.get("/api/v1/finance/expenses", headers=cust_h).status_code == 403
    assert client.get("/api/v1/approvals", headers=cust_h).status_code == 403
    assert client.get(f"/api/v1/quotations/{q['id']}", headers=cust_h).status_code == 403
    assert client.get(f"/api/v1/quotations/{q['id']}/pdf", headers=cust_h).status_code == 403
    assert client.get("/api/v1/quotations", headers=cust_h).json() == []

    # Ops approves via /approvals/{id}/decide -> synchronized Quotation becomes APPROVED_INTERNAL
    approvals = client.get("/api/v1/approvals?status=PENDING", headers=ops_h).json()
    assert len(approvals) == 1
    dec = client.post(
        f"/api/v1/approvals/{approvals[0]['id']}/decide",
        json={"decision": "APPROVED"},
        headers=ops_h,
    )
    assert dec.status_code == 200
    assert client.get(f"/api/v1/quotations/{q['id']}", headers=sales_h).json()["offer_status"] == "APPROVED_INTERNAL"

    # Send quote -> customer now sees quote with internal cost_amount & markup_amount redacted
    client.post(f"/api/v1/quotations/{q['id']}/send", headers=sales_h)
    cust_q = client.get(f"/api/v1/quotations/{q['id']}", headers=cust_h).json()
    assert cust_q["markup_amount"] is None
    assert all(it["cost_amount"] is None and it["markup_amount"] is None for it in cust_q["items"])

    # PDF generation handles XML special chars (&, <, >) safely without 500 error
    pdf = client.get(f"/api/v1/quotations/{q['id']}/pdf", headers=cust_h)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
