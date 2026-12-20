"""Automated verification suite for Indian GST regimes, GSTR-1 export, payment proofs, logo PDFs,
quotation revision requests, LCL consolidation allocation, container detention tracking, PDF triage, and messaging."""

import io
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.core.messaging import dispatch_email, dispatch_push_to_users
from app.models.governance import IntegrationLog, Notification
from app.workers.runner import run_periodic_checks_once
from tests.conftest import auth_headers, create_test_user
from tests.test_phase2_3_crm_enquiries_pricing import _setup_master_lane


def _make_png_logo_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (60, 24), color=(15, 23, 42))
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_text_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 760
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


def _bootstrap_lane_and_users(client: TestClient, db: Session):
    admin = create_test_user(db, email="admin@vyaara.example.com", full_name="Admin", role_code="COMPANY_ADMIN")
    sales = create_test_user(db, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    ops = create_test_user(db, email="ops@vyaara.example.com", full_name="Ops", role_code="OPERATIONS_MANAGER")
    docs = create_test_user(db, email="docs@vyaara.example.com", full_name="Docs", role_code="DOCUMENTATION_EXEC")
    acc = create_test_user(db, email="accounts@vyaara.example.com", full_name="Accounts", role_code="ACCOUNTS_EXEC")

    admin_h = auth_headers(client, "admin@vyaara.example.com")
    sales_h = auth_headers(client, "sales@vyaara.example.com")
    ops_h = auth_headers(client, "ops@vyaara.example.com")
    docs_h = auth_headers(client, "docs@vyaara.example.com")
    acc_h = auth_headers(client, "accounts@vyaara.example.com")

    pol_id, pod_id, carrier_id = _setup_master_lane(client, admin_h)
    c1 = client.post(
        "/api/v1/customers",
        json={"customer_code": "EXT-01", "legal_name": "Surat Dyeing Mills Pvt Ltd", "gstin": "24AABCS1429B1Z5", "iec_code": "0512345678"},
        headers=sales_h,
    ).json()
    c2 = client.post(
        "/api/v1/customers",
        json={"customer_code": "EXT-02", "legal_name": "Navsari Yarns LLP", "gstin": "24AABCN8899C1Z1", "iec_code": "0598765432"},
        headers=sales_h,
    ).json()

    u1_resp = client.post(
        "/api/v1/users",
        json={
            "email": "cust1@ext.example.com",
            "full_name": "Customer One",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": c1["id"],
        },
        headers=admin_h,
    )
    assert u1_resp.status_code == 201
    client.post(
        "/api/v1/users",
        json={
            "email": "cust2@ext.example.com",
            "full_name": "Customer Two",
            "password": "StrongPass#2026!",
            "role_codes": ["CUSTOMER"],
            "customer_id": c2["id"],
        },
        headers=admin_h,
    )
    cust1_h = auth_headers(client, "cust1@ext.example.com")
    cust2_h = auth_headers(client, "cust2@ext.example.com")

    return {
        "admin": admin,
        "sales": sales,
        "ops": ops,
        "docs": docs,
        "acc": acc,
        "admin_h": admin_h,
        "sales_h": sales_h,
        "ops_h": ops_h,
        "docs_h": docs_h,
        "acc_h": acc_h,
        "cust1_h": cust1_h,
        "cust2_h": cust2_h,
        "cust1": c1,
        "cust2": c2,
        "pol_id": pol_id,
        "pod_id": pod_id,
        "carrier_id": carrier_id,
        "u1_id": u1_resp.json()["id"],
    }


def _create_shipment_for_customer(
    client: TestClient,
    *,
    sales_h: dict,
    ops_h: dict,
    cust_h: dict,
    pol_id: str,
    pod_id: str,
    carrier_id: str,
    shipment_type: str = "FCL",
    volume_cbm: str | None = None,
    gross_weight_kg: str = "12000.0000",
    rate_code: str = "EXT-RATE-01",
):
    today = date.today()
    rate_resp = client.post(
        "/api/v1/rates",
        json={
            "rate_code": rate_code,
            "source_type": "CARRIER",
            "source_name": "Verified Carrier Contract",
            "carrier_id": carrier_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "shipment_type": shipment_type,
            "currency_code": "INR",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
            "components": [
                {
                    "charge_code": "OFT",
                    "charge_name": "Ocean Freight",
                    "category": "FREIGHT",
                    "calc_basis": "PER_CBM" if shipment_type == "LCL" else "PER_CONTAINER",
                    "unit_rate": "4000.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "5.000",
                },
                {
                    "charge_code": "OTHC",
                    "charge_name": "Origin THC",
                    "category": "ORIGIN",
                    "calc_basis": "PER_SHIPMENT",
                    "unit_rate": "8000.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                },
                {
                    "charge_code": "DOC",
                    "charge_name": "Documentation Fee",
                    "category": "DOCUMENTATION",
                    "calc_basis": "PER_SHIPMENT",
                    "unit_rate": "2500.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                },
                {
                    "charge_code": "CUS",
                    "charge_name": "Customs Brokerage",
                    "category": "CUSTOMS",
                    "calc_basis": "PER_SHIPMENT",
                    "unit_rate": "3500.00",
                    "currency_code": "INR",
                    "tax_rate_percent": "18.000",
                },
            ],
        },
        headers=sales_h,
    )
    assert rate_resp.status_code == 201, rate_resp.text

    gross_dec = Decimal(gross_weight_kg)
    net_dec = (gross_dec - Decimal("200.0000")) if gross_dec > Decimal("500.0000") else gross_dec
    enq = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "Surat Dyeing Mills Pvt Ltd",
            "consignee_name": "Dubai Textile Trading LLC",
            "origin_city": "Surat",
            "origin_port_id": pol_id,
            "destination_city": "Dubai",
            "destination_port_id": pod_id,
            "shipment_type": shipment_type,
            "cargo_description": "Synthetic Dress Fabrics",
            "hs_code": "540752",
            "package_count": 40,
            "gross_weight_kg": gross_weight_kg,
            "net_weight_kg": str(net_dec),
            "volume_cbm": volume_cbm,
            "container_type": None if shipment_type == "LCL" else "20GP",
            "container_count": 0 if shipment_type == "LCL" else 1,
            "incoterm": "CFR",
        },
        headers=cust_h,
    )
    assert enq.status_code == 201, enq.text
    enq_json = enq.json()

    quote = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enq_json["id"],
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "rate_card_ids": [rate_resp.json()["id"]],
            "valid_until": str(today + timedelta(days=10)),
        },
        headers=sales_h,
    )
    assert quote.status_code == 201, quote.text
    q_json = quote.json()
    assert client.post(f"/api/v1/quotations/{q_json['id']}/send", headers=sales_h).status_code == 200
    assert (
        client.post(f"/api/v1/quotations/{q_json['id']}/decision", json={"decision": "ACCEPTED"}, headers=cust_h).status_code
        == 200
    )

    bkg = client.post("/api/v1/bookings", json={"quotation_id": q_json["id"], "carrier_id": carrier_id}, headers=ops_h)
    assert bkg.status_code == 201, bkg.text
    shp = client.post(
        f"/api/v1/bookings/{bkg.json()['id']}/confirm",
        json={
            "carrier_booking_ref": f"MAEU-{rate_code}",
            "vessel_name": "MV ARABIAN SEA",
            "voyage_number": "108W",
            "etd": datetime.now(UTC).isoformat(),
            "eta": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
        },
        headers=ops_h,
    )
    assert shp.status_code == 200, shp.text
    return enq_json, q_json, shp.json()


def test_gst_regimes_gstr1_csv_and_customer_payment_proof_workflow(client: TestClient, db_session: Session):
    env = _bootstrap_lane_and_users(client, db_session)
    _, _, shp = _create_shipment_for_customer(
        client,
        sales_h=env["sales_h"],
        ops_h=env["ops_h"],
        cust_h=env["cust1_h"],
        pol_id=env["pol_id"],
        pod_id=env["pod_id"],
        carrier_id=env["carrier_id"],
    )

    today = date.today()
    # 1. Intra-State Gujarat: 18% GST splits cleanly into 9% CGST + 9% SGST (INR 900 + 900)
    inv_intra = client.post(
        "/api/v1/finance/invoices",
        json={
            "shipment_id": shp["id"],
            "currency_code": "INR",
            "tax_regime": "INTRA_STATE_CGST_SGST",
            "place_of_supply_state": "Gujarat (24)",
            "issue_date": str(today),
            "due_date": str(today + timedelta(days=15)),
            "items": [{"description": "Origin THC", "sac_code": "996711", "quantity": "1", "unit_price": "10000.00", "tax_rate_percent": "18.000"}],
        },
        headers=env["acc_h"],
    )
    assert inv_intra.status_code == 201, inv_intra.text
    d1 = inv_intra.json()
    assert Decimal(d1["cgst_total"]) == Decimal("900.00")
    assert Decimal(d1["sgst_total"]) == Decimal("900.00")
    assert Decimal(d1["igst_total"]) == Decimal("0.00")
    assert Decimal(d1["grand_total"]) == Decimal("11800.00")
    assert client.post(f"/api/v1/finance/invoices/{d1['id']}/issue", headers=env["acc_h"]).status_code == 200

    # 2. Export under LUT Zero-Rated: overrides item tax rate cleanly to 0%
    inv_lut = client.post(
        "/api/v1/finance/invoices",
        json={
            "shipment_id": shp["id"],
            "currency_code": "INR",
            "tax_regime": "EXPORT_LUT_ZERO_RATED",
            "lut_number": "LUT-GJ-2026-009",
            "issue_date": str(today),
            "due_date": str(today + timedelta(days=15)),
            "items": [{"description": "Ocean Freight", "sac_code": "996521", "quantity": "1", "unit_price": "50000.00", "tax_rate_percent": "18.000"}],
        },
        headers=env["acc_h"],
    )
    assert inv_lut.status_code == 201, inv_lut.text
    d2 = inv_lut.json()
    assert Decimal(d2["tax_total"]) == Decimal("0.00")
    assert Decimal(d2["grand_total"]) == Decimal("50000.00")
    assert d2["lut_number"] == "LUT-GJ-2026-009"

    # Draft LUT invoice is NOT yet in GSTR-1 CSV; issued intra-state invoice IS in GSTR-1 CSV
    csv_resp = client.get("/api/v1/finance/invoices/export/gstr1.csv", headers=env["acc_h"])
    assert csv_resp.status_code == 200
    assert d1["invoice_number"] in csv_resp.text
    assert "INTRA_STATE_CGST_SGST" in csv_resp.text
    assert d2["invoice_number"] not in csv_resp.text
    assert client.get("/api/v1/finance/invoices/export/gstr1.csv", headers=env["cust1_h"]).status_code == 403

    # 3. Customer 1 submits Payment Proof with bank receipt PNG
    proof_resp = client.post(
        f"/api/v1/finance/invoices/{d1['id']}/payment-proof",
        data={
            "utr_reference": "HDFCR520261220001",
            "payment_method": "NEFT",
            "amount": "11800.00",
            "payment_date": str(today),
            "notes": "Paid via HDFC corporate banking",
        },
        files={"file": ("utr_advice.png", _make_png_logo_bytes(), "image/png")},
        headers=env["cust1_h"],
    )
    assert proof_resp.status_code == 201, proof_resp.text
    proof_id = proof_resp.json()["id"]
    assert proof_resp.json()["status"] == "PENDING_VERIFICATION"

    # Cross-customer isolation on payment proofs
    assert client.get(f"/api/v1/finance/payment-proofs/{proof_id}/download", headers=env["cust2_h"]).status_code == 403
    assert client.get("/api/v1/finance/payment-proofs", headers=env["cust2_h"]).json() == []
    assert client.get(f"/api/v1/finance/payment-proofs/{proof_id}/download", headers=env["acc_h"]).status_code == 200

    # Customer cannot approve own proof; Accounts approves & reconciles invoice
    assert (
        client.post(
            f"/api/v1/finance/payment-proofs/{proof_id}/decide",
            json={"decision": "APPROVED"},
            headers=env["cust1_h"],
        ).status_code
        == 403
    )
    decided = client.post(
        f"/api/v1/finance/payment-proofs/{proof_id}/decide",
        json={"decision": "APPROVED", "fx_rate_to_inr": "1.000000"},
        headers=env["acc_h"],
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "APPROVED"

    updated_inv = client.get(f"/api/v1/finance/invoices?q={d1['invoice_number']}", headers=env["cust1_h"]).json()[0]
    assert updated_inv["status"] == "PAID"
    assert Decimal(updated_inv["paid_amount"]) == Decimal("11800.00")


def test_company_logo_pdf_embedding_signatory_and_ai_pdf_triage(client: TestClient, db_session: Session):
    env = _bootstrap_lane_and_users(client, db_session)

    # Configure company & upload PNG logo
    assert (
        client.put(
            "/api/v1/settings/company",
            json={
                "legal_name": "Vyaara Maritime Services Pvt Ltd",
                "registered_address": "Ring Road, Surat, Gujarat",
                "city": "Surat",
                "state": "Gujarat",
                "country_code": "IN",
                "gstin": "24AABCV1111D1Z2",
                "iec_code": "0511223344",
            },
            headers=env["admin_h"],
        ).status_code
        == 200
    )
    logo_resp = client.post(
        "/api/v1/settings/company/logo",
        files={"file": ("logo.png", _make_png_logo_bytes(), "image/png")},
        headers=env["admin_h"],
    )
    assert logo_resp.status_code == 200, logo_resp.text

    enq, quote, shp = _create_shipment_for_customer(
        client,
        sales_h=env["sales_h"],
        ops_h=env["ops_h"],
        cust_h=env["cust1_h"],
        pol_id=env["pol_id"],
        pod_id=env["pod_id"],
        carrier_id=env["carrier_id"],
        rate_code="PDF-LOGO-RATE",
    )

    # Verify Quotation PDF embeds company logo image
    q_pdf = client.get(f"/api/v1/quotations/{quote['id']}/pdf", headers=env["sales_h"])
    assert q_pdf.status_code == 200
    q_reader = PdfReader(io.BytesIO(q_pdf.content))
    assert len(q_reader.pages[0].images) >= 1

    # Add container + seal so HOUSE_BL template required fields pass cleanly
    assert (
        client.post(
            f"/api/v1/shipments/{shp['id']}/containers",
            json={
                "container_number": "MSKU9001234",
                "container_type": "20GP",
                "seal_number": "SL-9001",
                "tare_weight_kg": "2200.0000",
                "vgm_weight_kg": "14200.0000",
                "packages_count": 40,
                "gross_weight_kg": "12000.0000",
            },
            headers=env["ops_h"],
        ).status_code
        == 201
    )

    # Verify Issued Shipping Document PDF embeds company logo & Authorized Signatory block
    doc = client.post(
        "/api/v1/documents",
        json={"shipment_id": shp["id"], "doc_type": "HOUSE_BL", "structured_data": {"bl_number": "HBL-9001"}},
        headers=env["docs_h"],
    ).json()
    assert client.post(f"/api/v1/documents/{doc['id']}/approve", headers=env["docs_h"]).status_code == 200
    assert (
        client.post(
            f"/api/v1/documents/{doc['id']}/issue",
            json={"document_number": "HBL-9001", "signed_by_name": "R. Patel", "customer_visible": True},
            headers=env["docs_h"],
        ).status_code
        == 200
    )
    doc_pdf = client.get(f"/api/v1/documents/{doc['id']}/versions/1/download", headers=env["cust1_h"])
    assert doc_pdf.status_code == 200
    doc_reader = PdfReader(io.BytesIO(doc_pdf.content))
    assert len(doc_reader.pages[0].images) >= 1
    assert "Authorized Signatory: R. Patel" in (doc_reader.pages[0].extract_text() or "")

    # Upload real PDF attachment to enquiry & run pypdf AI triage
    sample_pdf = _make_text_pdf_bytes(
        [
            "COMMERCIAL PACKING LIST",
            "Shipper: Surat Silk Mills",
            "Consignee: Al Dubai Textile LLC",
            "HS Code: 54075200",
            "Gross Weight: 18500 KG",
            "Equipment: 20GP FCL",
        ]
    )
    att = client.post(
        f"/api/v1/enquiries/{enq['id']}/attachments",
        data={"attachment_type": "PACKING_LIST"},
        files={"file": ("packing_list.pdf", sample_pdf, "application/pdf")},
        headers=env["cust1_h"],
    )
    assert att.status_code == 201, att.text
    triage = client.post(f"/api/v1/ai/triage-attachment/{enq['id']}/{att.json()['id']}", headers=env["sales_h"])
    assert triage.status_code == 201, triage.text
    extracted = triage.json()["extracted_fields"]
    assert extracted.get("hs_code") == "54075200"
    assert extracted.get("container_type") == "20GP"


def test_lcl_consolidation_detention_alerts_revision_and_messaging(
    client: TestClient, db_session: Session, monkeypatch
):
    env = _bootstrap_lane_and_users(client, db_session)

    # Create 2 LCL shipments (10 CBM + 15 CBM = 25 CBM)
    _, _, s1 = _create_shipment_for_customer(
        client,
        sales_h=env["sales_h"],
        ops_h=env["ops_h"],
        cust_h=env["cust1_h"],
        pol_id=env["pol_id"],
        pod_id=env["pod_id"],
        carrier_id=env["carrier_id"],
        shipment_type="LCL",
        volume_cbm="10.0000",
        gross_weight_kg="5000.0000",
        rate_code="LCL-RATE-1",
    )
    # Need a quotation to test request-revision while SENT (before acceptance)
    enq_rev = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "Surat Dyeing Mills Pvt Ltd",
            "consignee_name": "Jebel Traders",
            "origin_city": "Surat",
            "origin_port_id": env["pol_id"],
            "destination_city": "Dubai",
            "destination_port_id": env["pod_id"],
            "shipment_type": "FCL",
            "cargo_description": "Dyed Polyester Yarn",
            "package_count": 30,
            "gross_weight_kg": "9000.0000",
            "net_weight_kg": "8600.0000",
            "container_type": "20GP",
            "container_count": 1,
            "incoterm": "FOB",
        },
        headers=env["cust1_h"],
    ).json()
    _, _, s2 = _create_shipment_for_customer(
        client,
        sales_h=env["sales_h"],
        ops_h=env["ops_h"],
        cust_h=env["cust2_h"],
        pol_id=env["pol_id"],
        pod_id=env["pod_id"],
        carrier_id=env["carrier_id"],
        shipment_type="LCL",
        volume_cbm="15.0000",
        gross_weight_kg="7000.0000",
        rate_code="LCL-RATE-2",
    )

    # Test Customer Quotation Revision Request
    today = date.today()
    r_fcl = client.post(
        "/api/v1/rates",
        json={
            "rate_code": "REV-FCL-RATE",
            "source_type": "CARRIER",
            "source_name": "Maersk Line",
            "carrier_id": env["carrier_id"],
            "origin_port_id": env["pol_id"],
            "destination_port_id": env["pod_id"],
            "currency_code": "INR",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
            "components": [
                {"charge_code": "OFT", "charge_name": "Freight", "category": "FREIGHT", "calc_basis": "PER_CONTAINER", "unit_rate": "45000", "currency_code": "INR"},
                {"charge_code": "OTHC", "charge_name": "THC", "category": "ORIGIN", "calc_basis": "PER_CONTAINER", "unit_rate": "9000", "currency_code": "INR"},
                {"charge_code": "DOC", "charge_name": "Doc", "category": "DOCUMENTATION", "calc_basis": "PER_SHIPMENT", "unit_rate": "2000", "currency_code": "INR"},
                {"charge_code": "CUS", "charge_name": "Cus", "category": "CUSTOMS", "calc_basis": "PER_SHIPMENT", "unit_rate": "3000", "currency_code": "INR"},
            ],
        },
        headers=env["sales_h"],
    ).json()
    q_rev = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enq_rev["id"],
            "origin_port_id": env["pol_id"],
            "destination_port_id": env["pod_id"],
            "quote_currency": "INR",
            "rate_card_ids": [r_fcl["id"]],
            "valid_until": str(today + timedelta(days=10)),
        },
        headers=env["sales_h"],
    ).json()
    assert client.post(f"/api/v1/quotations/{q_rev['id']}/send", headers=env["sales_h"]).status_code == 200
    rev_req = client.post(
        f"/api/v1/quotations/{q_rev['id']}/request-revision",
        json={"reason": "Requesting 14 free days at Jebel Ali"},
        headers=env["cust1_h"],
    )
    assert rev_req.status_code == 200
    assert (
        db_session.query(Notification)
        .filter(Notification.entity_type == "quotation", Notification.entity_id == str(q_rev["id"]))
        .count()
        >= 1
    )

    # LCL Master Consolidation + deterministic Decimal CBM cost split (10/25 & 15/25 of 100000 INR = 40000 & 60000)
    cons = client.post(
        "/api/v1/consolidations",
        json={
            "mbl_number": "MBL-CON-4401",
            "carrier_id": env["carrier_id"],
            "pol_id": env["pol_id"],
            "pod_id": env["pod_id"],
            "container_number": "MSKU4455667",
            "container_type": "40HC",
            "total_master_cost_inr": "100000.00",
        },
        headers=env["ops_h"],
    )
    assert cons.status_code == 201, cons.text
    cons_id = cons.json()["id"]
    assert client.post(
        f"/api/v1/consolidations/{cons_id}/assign-shipments",
        json={"shipment_ids": [s1["id"], s2["id"]]},
        headers=env["ops_h"],
    ).status_code == 200
    details = client.get(f"/api/v1/consolidations/{cons_id}", headers=env["ops_h"]).json()
    assert details["allocation_basis"] == "CBM"
    alloc_map = {row["shipment_id"]: Decimal(row["allocated_master_cost_inr"]) for row in details["shipments"]}
    assert alloc_map[s1["id"]] == Decimal("40000.00")
    assert alloc_map[s2["id"]] == Decimal("60000.00")
    assert sum(alloc_map.values()) == Decimal("100000.00")

    # Container Detention tracking + worker alert when overdue (>7 POL free days)
    cont = client.post(
        f"/api/v1/shipments/{s1['id']}/containers",
        json={
            "container_number": "TCLU9988776",
            "container_type": "40HC",
            "packages_count": 40,
            "gross_weight_kg": "5000.0000",
            "free_days_pol": 7,
            "free_days_pod": 10,
            "gate_out_empty_at": (datetime.now(UTC) - timedelta(days=11)).isoformat(),
        },
        headers=env["ops_h"],
    )
    assert cont.status_code == 201, cont.text
    trk = client.get(f"/api/v1/shipments/{s1['id']}/tracking", headers=env["cust1_h"]).json()
    det = trk["container_detention"][0]
    assert det["pol_over_free_days"] is True
    assert det["elapsed_pol_days"] >= 11

    class _Ctx:
        def __enter__(self):
            return db_session

        def __exit__(self, *args):
            pass

    monkeypatch.setattr("app.workers.runner.SessionLocal", lambda: _Ctx())
    summary = run_periodic_checks_once()
    assert summary["detention_alerts"] == 1
    assert (
        db_session.query(Notification)
        .filter(Notification.entity_type == "container_detention", Notification.entity_id == str(cont.json()["id"]))
        .count()
        >= 1
    )

    # Device push token registration + safe PENDING_AUTHORIZED_CREDENTIALS logging for unconfigured SMTP/FCM
    dev = client.post(
        "/api/v1/notifications/devices",
        json={"platform": "ANDROID", "token": "fcm-test-token-1234567890"},
        headers=env["cust1_h"],
    )
    assert dev.status_code == 201
    assert (
        client.delete("/api/v1/notifications/devices/fcm-test-token-1234567890", headers=env["cust1_h"]).status_code
        == 200
    )

    # Re-register active device and verify dispatch_email & dispatch_push_to_users record honest pending states
    assert (
        client.post(
            "/api/v1/notifications/devices",
            json={"platform": "ANDROID", "token": "fcm-active-token-987654321"},
            headers=env["cust1_h"],
        ).status_code
        == 201
    )
    assert (
        dispatch_email(
            db_session,
            to_email="cust1@ext.example.com",
            subject="Test Email",
            body="Testing unconfigured SMTP safe state",
            entity_type="test",
        )
        == "PENDING_AUTHORIZED_CREDENTIALS"
    )
    assert (
        dispatch_push_to_users(
            db_session,
            user_ids=[env["u1_id"]],
            title="Shipment Update",
            body="Testing unconfigured FCM safe state",
            entity_type="test",
        )
        == "PENDING_AUTHORIZED_CREDENTIALS"
    )
    db_session.commit()
    providers = {row.provider: row.status for row in db_session.query(IntegrationLog).all()}
    assert providers["SMTP"] == "PENDING_AUTHORIZED_CREDENTIALS"
    assert providers["FCM"] == "PENDING_AUTHORIZED_CREDENTIALS"
