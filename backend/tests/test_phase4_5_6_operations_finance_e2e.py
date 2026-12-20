"""Phase 4-6 end-to-end operational, document, customs, financial, concurrency, and security tests."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers, create_test_user
from tests.test_phase2_3_crm_enquiries_pricing import _setup_master_lane


def test_full_export_workflow_and_financial_reconciliation(client: TestClient, db_session: Session):
    # Create full operational team + two separate customers (for isolation verification)
    create_test_user(db_session, email="admin@vyaara.example.com", full_name="Admin", role_code="COMPANY_ADMIN")
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    create_test_user(db_session, email="ops@vyaara.example.com", full_name="Ops", role_code="OPERATIONS_MANAGER")
    create_test_user(db_session, email="docs@vyaara.example.com", full_name="Docs", role_code="DOCUMENTATION_EXEC")
    create_test_user(db_session, email="customs@vyaara.example.com", full_name="Customs", role_code="CUSTOMS_COORDINATOR")
    create_test_user(db_session, email="accounts@vyaara.example.com", full_name="Accounts", role_code="ACCOUNTS_EXEC")

    admin_h = auth_headers(client, "admin@vyaara.example.com")
    sales_h = auth_headers(client, "sales@vyaara.example.com")
    ops_h = auth_headers(client, "ops@vyaara.example.com")
    docs_h = auth_headers(client, "docs@vyaara.example.com")
    customs_h = auth_headers(client, "customs@vyaara.example.com")
    acc_h = auth_headers(client, "accounts@vyaara.example.com")

    pol_id, pod_id, carrier_id = _setup_master_lane(client, admin_h)
    cha = client.post(
        "/api/v1/master/vendors",
        json={"vendor_code": "CHA-SURAT-01", "legal_name": "Gujarat Customs Brokers LLP", "vendor_type": "CHA"},
        headers=ops_h,
    )
    assert cha.status_code == 201
    vendor_id = cha.json()["id"]

    c1 = client.post(
        "/api/v1/customers",
        json={"customer_code": "EXP-01", "legal_name": "Surat Dyeing Exports", "iec_code": "0512345678"},
        headers=sales_h,
    ).json()
    c2 = client.post(
        "/api/v1/customers",
        json={"customer_code": "EXP-02", "legal_name": "Other Exporter Pvt Ltd", "iec_code": "0599999999"},
        headers=sales_h,
    ).json()

    client.post(
        "/api/v1/users",
        json={
            "email": "cust1@exp1.example.com",
            "full_name": "Cust One",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": c1["id"],
        },
        headers=admin_h,
    )
    client.post(
        "/api/v1/users",
        json={
            "email": "cust2@exp2.example.com",
            "full_name": "Cust Two",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": c2["id"],
        },
        headers=admin_h,
    )
    cust1_h = auth_headers(client, "cust1@exp1.example.com")
    cust2_h = auth_headers(client, "cust2@exp2.example.com")

    today = date.today()
    client.post(
        "/api/v1/rates",
        json={
            "rate_code": "FOB-CFR-INHZR-AEJEA",
            "source_type": "CARRIER",
            "source_name": "Maersk Verified Contract",
            "carrier_id": carrier_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "currency_code": "USD",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
            "components": [
                {"charge_code": "OFT", "charge_name": "Ocean Freight", "category": "FREIGHT", "calc_basis": "PER_CONTAINER", "unit_rate": "500.00", "currency_code": "USD"},
                {"charge_code": "OTHC", "charge_name": "Origin THC", "category": "ORIGIN", "calc_basis": "PER_CONTAINER", "unit_rate": "9000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
                {"charge_code": "DOC", "charge_name": "Documentation", "category": "DOCUMENTATION", "calc_basis": "PER_SHIPMENT", "unit_rate": "3000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
                {"charge_code": "CUS", "charge_name": "Customs Brokerage", "category": "CUSTOMS", "calc_basis": "PER_SHIPMENT", "unit_rate": "4000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
            ],
        },
        headers=sales_h,
    )

    enq = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "Surat Dyeing Exports",
            "consignee_name": "Al Jebel Imports LLC",
            "origin_city": "Surat",
            "origin_port_id": pol_id,
            "destination_city": "Dubai",
            "destination_port_id": pod_id,
            "cargo_description": "Printed Cotton Fabrics",
            "hs_code": "52085200",
            "package_count": 80,
            "gross_weight_kg": "14000.0000",
            "net_weight_kg": "13200.0000",
            "container_type": "20GP",
            "container_count": 1,
            "incoterm": "CFR",
        },
        headers=cust1_h,
    ).json()

    quote = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enq["id"],
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=10)),
        },
        headers=sales_h,
    ).json()
    client.post(f"/api/v1/quotations/{quote['id']}/send", headers=sales_h)
    client.post(f"/api/v1/quotations/{quote['id']}/decision", json={"decision": "ACCEPTED"}, headers=cust1_h)

    # Booking + Shipment creation + duplicate booking protection
    bkg = client.post("/api/v1/bookings", json={"quotation_id": quote["id"], "carrier_id": carrier_id}, headers=ops_h)
    assert bkg.status_code == 201
    dup_bkg = client.post("/api/v1/bookings", json={"quotation_id": quote["id"], "carrier_id": carrier_id}, headers=ops_h)
    assert dup_bkg.status_code == 409

    shp = client.post(
        f"/api/v1/bookings/{bkg.json()['id']}/confirm",
        json={
            "carrier_booking_ref": "MAEU99887766",
            "vessel_name": "MV MAERSK GUJARAT",
            "voyage_number": "412W",
            "etd": datetime.now(UTC).isoformat(),
            "eta": (datetime.now(UTC) + timedelta(days=6)).isoformat(),
        },
        headers=ops_h,
    )
    assert shp.status_code == 200
    shipment_id = shp.json()["id"]

    # Cross-customer isolation: Customer 2 CANNOT read Customer 1's shipment or tracking
    assert client.get(f"/api/v1/shipments/{shipment_id}", headers=cust2_h).status_code == 403
    assert client.get(f"/api/v1/shipments/{shipment_id}/tracking", headers=cust2_h).status_code == 403

    # Add Container + Milestone
    cont = client.post(
        f"/api/v1/shipments/{shipment_id}/containers",
        json={
            "container_number": "MSKU1234567",
            "container_type": "20GP",
            "seal_number": "SL-88123",
            "tare_weight_kg": "2250.0000",
            "vgm_weight_kg": "16250.0000",
            "packages_count": 80,
            "gross_weight_kg": "14000.0000",
        },
        headers=ops_h,
    )
    assert cont.status_code == 201

    ms = client.post(
        f"/api/v1/shipments/{shipment_id}/milestones",
        json={
            "milestone_code": "GATE_IN_POL",
            "title": "Container Gated In at Hazira Terminal",
            "location": "Hazira, Surat",
            "event_time": datetime.now(UTC).isoformat(),
            "is_actual": True,
        },
        headers=ops_h,
    )
    assert ms.status_code == 201

    # Document Workflow: Draft House BL -> Validate -> Approve -> Official Issue -> Auditable Revision
    doc = client.post(
        "/api/v1/documents",
        json={
            "shipment_id": shipment_id,
            "doc_type": "HOUSE_BL",
            "structured_data": {"bl_number": "VYA-HBL-0001"},
            "customer_visible": False,
        },
        headers=docs_h,
    )
    assert doc.status_code == 201
    doc_id = doc.json()["id"]
    # Customer cannot download internal draft before customer_visible=True
    assert client.get(f"/api/v1/documents/{doc_id}/versions/1/download", headers=cust1_h).status_code == 403
    # Cannot issue without internal approval
    assert (
        client.post(
            f"/api/v1/documents/{doc_id}/issue",
            json={"document_number": "VYA-HBL-0001", "signed_by_name": "Authorized Signatory"},
            headers=docs_h,
        ).status_code
        == 409
    )
    assert client.post(f"/api/v1/documents/{doc_id}/approve", headers=docs_h).status_code == 200
    issued_doc = client.post(
        f"/api/v1/documents/{doc_id}/issue",
        json={"document_number": "VYA-HBL-0001", "signed_by_name": "Authorized Signatory", "customer_visible": True},
        headers=docs_h,
    )
    assert issued_doc.status_code == 200
    assert issued_doc.json()["issuance_status"] == "OFFICIALLY_ISSUED"
    assert client.get(f"/api/v1/documents/{doc_id}/versions/1/download", headers=cust1_h).status_code == 200

    # Revision creates v2 and resets issuance status for re-approval
    rev = client.post(
        f"/api/v1/documents/{doc_id}/versions",
        json={"structured_data": {"bl_number": "VYA-HBL-0001", "marks": "UPDATED MARKS"}, "change_reason": "Consignee requested marks amendment"},
        headers=docs_h,
    )
    assert rev.status_code == 200
    assert rev.json()["current_version"] == 2
    assert rev.json()["issuance_status"] == "INTERNAL_REVIEW"

    # Customs Coordination: cannot authorize before mandatory checklist items pass
    blocked_customs = client.post(f"/api/v1/customs/shipments/{shipment_id}/authorize-filing", headers=customs_h)
    assert blocked_customs.status_code == 422

    client.patch(
        f"/api/v1/customs/shipments/{shipment_id}",
        json={
            "customs_broker_vendor_id": vendor_id,
            "iec_verified": True,
            "iec_number": "0512345678",
            "ad_code": "6390001",
            "restricted_goods_checked": True,
            "restricted_goods_status": "CLEAR",
        },
        headers=customs_h,
    )
    for code in ["IEC_VERIFIED", "AD_CODE_REGISTERED", "HS_CODE_RESTRICTED_CHECK", "INVOICE_PACKING_CROSSCHECK"]:
        r = client.post(
            f"/api/v1/customs/shipments/{shipment_id}/checklist/{code}",
            json={"status": "PASSED", "remarks": "Verified against exporter docs"},
            headers=customs_h,
        )
        assert r.status_code == 200

    auth_customs = client.post(f"/api/v1/customs/shipments/{shipment_id}/authorize-filing", headers=customs_h)
    assert auth_customs.status_code == 200
    assert auth_customs.json()["clearance_status"] == "READY_FOR_FILING"
    assert auth_customs.json()["external_channel_status"] == "PENDING_AUTHORIZED_ICEGATE_CREDENTIALS"

    # Finance: Invoice + Idempotency + Issue + Credit Note + Vendor Bill + Expense + Payment + Profitability
    inv_payload = {
        "shipment_id": shipment_id,
        "currency_code": "INR",
        "fx_rate_to_inr": "1.000000",
        "issue_date": str(today),
        "due_date": str(today + timedelta(days=15)),
        "idempotency_key": f"inv-{shipment_id}-1",
        "items": [
            {"description": "Ocean Freight Hazira-Jebel Ali", "sac_code": "9965", "quantity": "1", "unit_price": "50000.00", "tax_rate_percent": "0.000"},
            {"description": "Origin Handling & Documentation", "sac_code": "9967", "quantity": "1", "unit_price": "20000.00", "tax_rate_percent": "18.000"},
        ],
    }
    inv1 = client.post("/api/v1/finance/invoices", json=inv_payload, headers=acc_h)
    inv2 = client.post("/api/v1/finance/invoices", json=inv_payload, headers=acc_h)
    assert inv1.status_code == 201
    assert inv2.json()["id"] == inv1.json()["id"]  # Idempotent deduplication
    inv_id = inv1.json()["id"]
    assert Decimal(inv1.json()["grand_total"]) == Decimal("73600.00")

    # Issue invoice (cannot receive payment before issue)
    assert (
        client.post(
            "/api/v1/finance/payments",
            json={"direction": "INBOUND_RECEIPT", "invoice_id": inv_id, "amount": "10000.00", "payment_method": "NEFT", "payment_date": str(today)},
            headers=acc_h,
        ).status_code
        == 409
    )
    assert client.post(f"/api/v1/finance/invoices/{inv_id}/issue", headers=acc_h).status_code == 200

    # Credit note of 3600.00 reduces net revenue to 70000.00
    cn = client.post(
        f"/api/v1/finance/invoices/{inv_id}/adjust",
        json={
            "adjustment_type": "CREDIT_NOTE",
            "issue_date": str(today),
            "due_date": str(today),
            "reason": "Waived documentation surcharge",
            "items": [{"description": "Fee waiver", "quantity": "1", "unit_price": "3600.00", "tax_rate_percent": "0.000"}],
        },
        headers=acc_h,
    )
    assert cn.status_code == 201

    # Vendor bill 45000.00 + Expense 5000.00 -> Total cost 50000.00 -> Net profit 20000.00
    assert (
        client.post(
            "/api/v1/finance/vendor-bills",
            json={"bill_number": "VB-001", "vendor_id": vendor_id, "shipment_id": shipment_id, "subtotal": "45000.00", "tax_total": "0.00", "bill_date": str(today), "due_date": str(today + timedelta(days=30))},
            headers=acc_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/finance/expenses",
            json={"shipment_id": shipment_id, "category": "SEAL_CHARGES", "description": "Electronic container seal", "amount": "5000.00", "incurred_date": str(today)},
            headers=acc_h,
        ).status_code
        == 201
    )

    # Overpayment blocked
    overpay = client.post(
        "/api/v1/finance/payments",
        json={"direction": "INBOUND_RECEIPT", "invoice_id": inv_id, "amount": "80000.00", "payment_method": "RTGS", "payment_date": str(today)},
        headers=acc_h,
    )
    assert overpay.status_code == 422

    # Partial payment 40000.00 recorded cleanly
    pay = client.post(
        "/api/v1/finance/payments",
        json={"direction": "INBOUND_RECEIPT", "invoice_id": inv_id, "amount": "40000.00", "payment_method": "RTGS", "payment_date": str(today), "bank_reference": "UTR123456"},
        headers=acc_h,
    )
    assert pay.status_code == 201

    prof = client.get(f"/api/v1/finance/shipments/{shipment_id}/profitability", headers=acc_h)
    assert prof.status_code == 200
    p = prof.json()
    assert Decimal(p["invoiced_revenue_inr"]) == Decimal("73600.00")
    assert Decimal(p["credit_notes_inr"]) == Decimal("3600.00")
    assert Decimal(p["net_revenue_inr"]) == Decimal("70000.00")
    assert Decimal(p["total_cost_inr"]) == Decimal("50000.00")
    assert Decimal(p["gross_profit_inr"]) == Decimal("20000.00")
    assert Decimal(p["customer_outstanding_inr"]) == Decimal("30000.00")
