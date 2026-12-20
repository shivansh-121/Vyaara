"""Phase 2 & 3 tests: Master data, CRM/KYC, Enquiries, Deterministic Decimal Pricing Engine, Quotations, PDFs."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers, create_test_user


def _setup_master_lane(client: TestClient, admin_headers: dict[str, str]):
    # Create configurable POL & POD
    hazira = client.post(
        "/api/v1/master/ports",
        json={
            "unlocode": "INHZR",
            "name": "Hazira Port",
            "city": "Surat",
            "state": "Gujarat",
            "country_code": "IN",
            "port_type": "SEA",
        },
        headers=admin_headers,
    )
    assert hazira.status_code == 201
    jebel_ali = client.post(
        "/api/v1/master/ports",
        json={
            "unlocode": "AEJEA",
            "name": "Jebel Ali Port",
            "city": "Dubai",
            "state": "Dubai",
            "country_code": "AE",
            "port_type": "SEA",
        },
        headers=admin_headers,
    )
    assert jebel_ali.status_code == 201

    carrier = client.post(
        "/api/v1/master/carriers",
        json={"scac_code": "MAEU", "name": "Maersk Line", "carrier_type": "SEA_LINE"},
        headers=admin_headers,
    )
    assert carrier.status_code == 201

    today = date.today()
    fx = client.post(
        "/api/v1/master/exchange-rates",
        json={
            "base_currency": "USD",
            "quote_currency": "INR",
            "rate": "84.500000",
            "source": "Treasury Reference Rate",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
        },
        headers=admin_headers,
    )
    assert fx.status_code == 201
    return hazira.json()["id"], jebel_ali.json()["id"], carrier.json()["id"]


def test_deterministic_pricing_regression_and_immutability(client: TestClient, db_session: Session):
    create_test_user(db_session, email="admin@vyaara.example.com", full_name="Admin", role_code="COMPANY_ADMIN")
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    create_test_user(db_session, email="ops@vyaara.example.com", full_name="Ops", role_code="OPERATIONS_MANAGER")

    admin_h = auth_headers(client, "admin@vyaara.example.com")
    sales_h = auth_headers(client, "sales@vyaara.example.com")
    ops_h = auth_headers(client, "ops@vyaara.example.com")

    pol_id, pod_id, carrier_id = _setup_master_lane(client, admin_h)

    # Create Customer + register customer portal user
    cust_resp = client.post(
        "/api/v1/customers",
        json={
            "customer_code": "CUST-SURAT-01",
            "legal_name": "Surat Loom Exports LLP",
            "gstin": "24AABCS1429B1Z5",
            "iec_code": "0512345678",
            "city": "Surat",
            "state": "Gujarat",
            "country_code": "IN",
            "default_currency_code": "INR",
        },
        headers=sales_h,
    )
    assert cust_resp.status_code == 201
    customer_id = cust_resp.json()["id"]

    cust_user = client.post(
        "/api/v1/users",
        json={
            "email": "exporter@suratloom.example.com",
            "full_name": "Surat Loom Director",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": customer_id,
        },
        headers=admin_h,
    )
    assert cust_user.status_code == 201
    cust_h = auth_headers(client, "exporter@suratloom.example.com")

    # Upload KYC document and verify isolation
    kyc_up = client.post(
        f"/api/v1/customers/{customer_id}/kyc-documents",
        data={"doc_type": "IEC_CERT"},
        files={"file": ("iec.pdf", b"%PDF-1.4 fake iec payload", "application/pdf")},
        headers=cust_h,
    )
    assert kyc_up.status_code == 201

    # Customer creates enquiry
    enq_resp = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "Surat Loom Exports LLP",
            "consignee_name": "Dubai Textile Trading LLC",
            "origin_city": "Surat",
            "origin_port_id": pol_id,
            "destination_city": "Dubai",
            "destination_port_id": pod_id,
            "transport_mode": "SEA",
            "operation_type": "EXPORT",
            "shipment_type": "FCL",
            "cargo_description": "Dyed Polyester Suiting Fabrics",
            "hs_code": "54075200",
            "package_count": 120,
            "gross_weight_kg": "28000.0000",
            "net_weight_kg": "26500.0000",
            "container_type": "20GP",
            "container_count": 2,
            "cargo_value": "55000.00",
            "cargo_value_currency": "USD",
            "incoterm": "CIF",
            "is_dangerous_goods": False,
        },
        headers=cust_h,
    )
    assert enq_resp.status_code == 201, enq_resp.text
    enquiry_id = enq_resp.json()["id"]

    # Attach Commercial Invoice to enquiry
    att = client.post(
        f"/api/v1/enquiries/{enquiry_id}/attachments",
        data={"attachment_type": "COMMERCIAL_INVOICE"},
        files={"file": ("ci.pdf", b"%PDF-1.4 invoice content", "application/pdf")},
        headers=cust_h,
    )
    assert att.status_code == 201

    # Attempting to calculate quote BEFORE rates exist MUST FAIL SAFELY with 422
    today = date.today()
    no_rate_quote = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enquiry_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=14)),
        },
        headers=sales_h,
    )
    assert no_rate_quote.status_code == 422
    assert no_rate_quote.json()["detail"]["code"] == "MISSING_RATE_COMPONENTS"

    # Create valid Rate Card for Hazira -> Jebel Ali 20GP
    rate_resp = client.post(
        "/api/v1/rates",
        json={
            "rate_code": "MAEU-INHZR-AEJEA-20GP-01",
            "source_type": "CARRIER",
            "source_name": "Maersk Contract Q4",
            "carrier_id": carrier_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "transport_mode": "SEA",
            "shipment_type": "FCL",
            "container_type": "20GP",
            "currency_code": "USD",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
            "components": [
                {
                    "charge_code": "OFT",
                    "charge_name": "Ocean Freight",
                    "category": "FREIGHT",
                    "calc_basis": "PER_CONTAINER",
                    "unit_rate": "450.000000",
                    "min_amount": "0.00",
                    "currency_code": "USD",
                    "tax_rate_percent": "0.000",
                    "is_estimated": False,
                },
                {
                    "charge_code": "OTHC",
                    "charge_name": "Origin Terminal Handling",
                    "category": "ORIGIN",
                    "calc_basis": "PER_CONTAINER",
                    "unit_rate": "9500.000000",
                    "min_amount": "0.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                    "is_estimated": False,
                },
                {
                    "charge_code": "DOC",
                    "charge_name": "Documentation & BL Fee",
                    "category": "DOCUMENTATION",
                    "calc_basis": "PER_SHIPMENT",
                    "unit_rate": "3500.000000",
                    "min_amount": "3500.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                    "is_estimated": False,
                },
                {
                    "charge_code": "CUS",
                    "charge_name": "Export Customs Clearance",
                    "category": "CUSTOMS",
                    "calc_basis": "PER_SHIPMENT",
                    "unit_rate": "4500.000000",
                    "min_amount": "4500.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                    "is_estimated": False,
                },
            ],
        },
        headers=sales_h,
    )
    assert rate_resp.status_code == 201, rate_resp.text

    # Calculate Quotation -> assert exact independently computed Decimal values
    q_resp = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enquiry_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=14)),
            "payment_terms": "100% prior to BL release",
        },
        headers=sales_h,
    )
    assert q_resp.status_code == 201, q_resp.text
    q = q_resp.json()
    assert Decimal(q["freight_subtotal"]) == Decimal("83655.00")
    assert Decimal(q["origin_subtotal"]) == Decimal("20900.00")
    assert Decimal(q["destination_subtotal"]) == Decimal("0.00")
    assert Decimal(q["other_subtotal"]) == Decimal("8800.00")
    assert Decimal(q["markup_amount"]) == Decimal("10305.00")
    assert Decimal(q["tax_total"]) == Decimal("5346.00")
    assert Decimal(q["grand_total"]) == Decimal("118701.00")
    assert q["completeness_status"] == "COMPLETE_VERIFIED"
    assert q["is_confirmed_offer"] is True
    assert len(q["versions"]) == 1

    # Send to customer -> Customer accepts -> Accepted quotation is immutable
    sent = client.post(f"/api/v1/quotations/{q['id']}/send", headers=sales_h)
    assert sent.status_code == 200
    assert sent.json()["offer_status"] == "SENT"

    pdf_resp = client.get(f"/api/v1/quotations/{q['id']}/pdf", headers=cust_h)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    accepted = client.post(
        f"/api/v1/quotations/{q['id']}/decision",
        json={"decision": "ACCEPTED", "notes": "Proceed with Hazira loading"},
        headers=cust_h,
    )
    assert accepted.status_code == 200
    assert accepted.json()["offer_status"] == "ACCEPTED"

    # Attempt to recalculate accepted quotation MUST fail with 409 Conflict
    recalc_blocked = client.post(
        f"/api/v1/quotations/{q['id']}/recalculate",
        json={
            "enquiry_id": enquiry_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "15.00",
            "valid_until": str(today + timedelta(days=14)),
        },
        headers=sales_h,
    )
    assert recalc_blocked.status_code == 409

    # Test expired rate rejection & estimated component flagging
    expired_card = client.post(
        "/api/v1/rates",
        json={
            "rate_code": "EXP-CARD-01",
            "source_type": "CARRIER",
            "source_name": "Expired Rate",
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "currency_code": "USD",
            "valid_from": str(today - timedelta(days=30)),
            "valid_to": str(today - timedelta(days=1)),
            "components": [
                {
                    "charge_code": "OFT",
                    "charge_name": "Old Ocean Freight",
                    "category": "FREIGHT",
                    "calc_basis": "PER_CONTAINER",
                    "unit_rate": "300.000000",
                    "currency_code": "USD",
                }
            ],
        },
        headers=sales_h,
    )
    assert expired_card.status_code == 201
    exp_quote = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enquiry_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=14)),
            "rate_card_ids": [expired_card.json()["id"]],
        },
        headers=sales_h,
    )
    assert exp_quote.status_code == 422

    # Ensure ops approval works when quote contains estimated component
    est_card = client.post(
        "/api/v1/rates",
        json={
            "rate_code": "EST-DAP-01",
            "source_type": "VENDOR",
            "source_name": "Dubai Dest Estimate",
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "currency_code": "INR",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=10)),
            "components": [
                {
                    "charge_code": "DTHC",
                    "charge_name": "Destination THC (Estimated)",
                    "category": "DESTINATION",
                    "calc_basis": "PER_CONTAINER",
                    "unit_rate": "12000.000000",
                    "currency_code": "INR",
                    "is_estimated": True,
                }
            ],
        },
        headers=sales_h,
    )
    assert est_card.status_code == 201
    est_q = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enquiry_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=14)),
            "rate_card_ids": [rate_resp.json()["id"], est_card.json()["id"]],
        },
        headers=sales_h,
    )
    assert est_q.status_code == 201
    est_data = est_q.json()
    assert est_data["completeness_status"] == "CONTAINS_ESTIMATES"
    assert est_data["offer_status"] == "PENDING_APPROVAL"
    assert est_data["is_confirmed_offer"] is False
    # Ops approves internal review; quote remains non-confirmed because it contains estimates
    ops_app = client.post(f"/api/v1/quotations/{est_data['id']}/approve", headers=ops_h)
    assert ops_app.status_code == 200
    assert ops_app.json()["is_confirmed_offer"] is False
