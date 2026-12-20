"""Cross-app notification, tracking customs status, and live Uvicorn HTTP lifecycle verification."""

import os
import socket
import subprocess
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers, create_test_user
from tests.test_phase2_3_crm_enquiries_pricing import _setup_master_lane


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_cross_app_notifications_isolation_and_customs_tracking(client: TestClient, db_session: Session):
    """Verify notifications flow bidirectionally between Customer and Admin/Staff and mark-read enforces ownership."""
    create_test_user(db_session, email="admin@notify.example.com", full_name="Admin", role_code="COMPANY_ADMIN")
    create_test_user(db_session, email="sales@notify.example.com", full_name="Sales", role_code="SALES_EXEC")
    create_test_user(db_session, email="ops@notify.example.com", full_name="Ops", role_code="OPERATIONS_MANAGER")
    create_test_user(db_session, email="docs@notify.example.com", full_name="Docs", role_code="DOCUMENTATION_EXEC")
    create_test_user(db_session, email="customs@notify.example.com", full_name="Customs", role_code="CUSTOMS_COORDINATOR")
    create_test_user(db_session, email="accounts@notify.example.com", full_name="Accounts", role_code="ACCOUNTS_EXEC")

    admin_h = auth_headers(client, "admin@notify.example.com")
    sales_h = auth_headers(client, "sales@notify.example.com")
    ops_h = auth_headers(client, "ops@notify.example.com")
    docs_h = auth_headers(client, "docs@notify.example.com")
    customs_h = auth_headers(client, "customs@notify.example.com")
    acc_h = auth_headers(client, "accounts@notify.example.com")

    client.put(
        "/api/v1/settings/company",
        json={
            "legal_name": "Vyaara Export Logistics Pvt Ltd",
            "registered_address": "Ring Road, Surat",
            "city": "Surat",
            "state": "Gujarat",
            "country_code": "IN",
            "min_margin_percent": "8.000",
            "approval_amount_threshold": "500000.00",
        },
        headers=admin_h,
    )
    pol_id, pod_id, carrier_id = _setup_master_lane(client, admin_h)

    today = date.today()
    client.post(
        "/api/v1/rates",
        json={
            "rate_code": "MAEU-NTFY-01",
            "source_type": "CARRIER",
            "source_name": "Maersk Line",
            "carrier_id": carrier_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "currency_code": "USD",
            "valid_from": str(today - timedelta(days=1)),
            "valid_to": str(today + timedelta(days=30)),
            "components": [
                {"charge_code": "OFT", "charge_name": "Ocean Freight", "category": "FREIGHT", "calc_basis": "PER_CONTAINER", "unit_rate": "600.00", "currency_code": "USD"},
                {"charge_code": "OTHC", "charge_name": "Origin THC", "category": "ORIGIN", "calc_basis": "PER_CONTAINER", "unit_rate": "9000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
                {"charge_code": "DOC", "charge_name": "Doc Fee", "category": "DOCUMENTATION", "calc_basis": "PER_SHIPMENT", "unit_rate": "3000.00", "currency_code": "INR"},
                {"charge_code": "CUS", "charge_name": "Customs Fee", "category": "CUSTOMS", "calc_basis": "PER_SHIPMENT", "unit_rate": "4000.00", "currency_code": "INR"},
            ],
        },
        headers=sales_h,
    )

    # 1. Customer registers from Mobile App & uploads KYC -> notifies Accounts & Admin
    reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "company_legal_name": "Surat Looms Export Pvt Ltd",
            "full_name": "Ramesh Patel",
            "email": "exporter@notify.example.com",
            "password": "StrongPass#2026!",
            "city": "Surat",
            "state": "Gujarat",
            "country_code": "IN",
            "iec_code": "0512345678",
        },
        headers={"X-Client-Type": "mobile"},
    )
    assert reg.status_code == 201, reg.text
    cust_token = reg.json()["access_token"]
    cust_id = reg.json()["user"]["customer_id"]
    cust_h = {"Authorization": f"Bearer {cust_token}"}

    kyc_up = client.post(
        f"/api/v1/customers/{cust_id}/kyc-documents",
        data={"doc_type": "IEC_CERT"},
        files={"file": ("iec_cert.pdf", b"%PDF-1.4 kyc cert", "application/pdf")},
        headers=cust_h,
    )
    assert kyc_up.status_code == 201, kyc_up.text
    kyc_doc_id = kyc_up.json()["id"]

    acc_notifs = client.get("/api/v1/notifications", headers=acc_h).json()
    assert any("KYC Document Uploaded" in n["title"] for n in acc_notifs)
    kyc_notif_id = next(n["id"] for n in acc_notifs if "KYC Document Uploaded" in n["title"])

    # Customer cannot mark staff notification as read (ownership isolation)
    assert client.post(f"/api/v1/notifications/{kyc_notif_id}/read", headers=cust_h).status_code == 404
    assert client.post(f"/api/v1/notifications/{kyc_notif_id}/read", headers=acc_h).json()["is_read"] is True

    # 2. Accounts verifies KYC -> notifies Customer
    ver = client.post(
        f"/api/v1/customers/{cust_id}/kyc-documents/{kyc_doc_id}/verify",
        json={"status": "VERIFIED"},
        headers=acc_h,
    )
    assert ver.status_code == 200
    assert any("KYC Document VERIFIED" in n["title"] for n in client.get("/api/v1/notifications", headers=cust_h).json())

    # 3. Customer submits enquiry + attachment -> notifies Sales & Ops
    enq = client.post(
        "/api/v1/enquiries",
        json={
            "shipper_name": "Surat Looms Export Pvt Ltd",
            "consignee_name": "Al-Futtaim Textiles LLC",
            "origin_city": "Surat",
            "origin_port_id": pol_id,
            "destination_city": "Dubai",
            "destination_port_id": pod_id,
            "cargo_description": "Woven polyester fabrics",
            "package_count": 30,
            "gross_weight_kg": "12000.00",
            "net_weight_kg": "11400.00",
            "container_type": "20GP",
            "container_count": 1,
            "incoterm": "CFR",
        },
        headers=cust_h,
    )
    assert enq.status_code == 201
    enq_id = enq.json()["id"]
    att = client.post(
        f"/api/v1/enquiries/{enq_id}/attachments",
        data={"attachment_type": "PACKING_LIST"},
        files={"file": ("packing.pdf", b"%PDF-1.4 packing list", "application/pdf")},
        headers=cust_h,
    )
    assert att.status_code == 201
    assert any("New Freight Enquiry" in n["title"] for n in client.get("/api/v1/notifications", headers=sales_h).json())
    assert client.get(f"/api/v1/enquiries/{enq_id}/attachments/{att.json()['id']}/download", headers=sales_h).status_code == 200

    # 4. Sales calculates & sends quotation -> Customer receives notification & accepts
    q = client.post(
        "/api/v1/quotations/calculate",
        json={
            "enquiry_id": enq_id,
            "origin_port_id": pol_id,
            "destination_port_id": pod_id,
            "quote_currency": "INR",
            "markup_percent": "10.00",
            "valid_until": str(today + timedelta(days=10)),
        },
        headers=sales_h,
    ).json()
    assert client.post(f"/api/v1/quotations/{q['id']}/send", headers=sales_h).status_code == 200
    assert any("Quotation Ready" in n["title"] for n in client.get("/api/v1/notifications", headers=cust_h).json())

    assert client.post(
        f"/api/v1/quotations/{q['id']}/decision",
        json={"decision": "ACCEPTED"},
        headers=cust_h,
    ).status_code == 200
    assert any("Quotation ACCEPTED" in n["title"] for n in client.get("/api/v1/notifications", headers=ops_h).json())

    # 5. Ops creates & confirms booking -> Customer receives Booking Confirmed + Milestone notifications
    bk = client.post("/api/v1/bookings", json={"quotation_id": q["id"]}, headers=ops_h).json()
    ship = client.post(
        f"/api/v1/bookings/{bk['id']}/confirm",
        json={
            "carrier_id": carrier_id,
            "carrier_booking_ref": "MAEU-JEA-9001",
            "vessel_name": "MV Arabian Star",
            "voyage_number": "412W",
        },
        headers=ops_h,
    ).json()
    ship_id = ship["id"]

    # Assign container + verified milestone -> notifies Customer
    assert (
        client.post(
            f"/api/v1/shipments/{ship_id}/containers",
            json={
                "container_number": "MSKU1234567",
                "container_type": "20GP",
                "seal_number": "SL-88123",
                "packages_count": 30,
                "gross_weight_kg": "12000.00",
            },
            headers=ops_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/shipments/{ship_id}/milestones",
            json={
                "milestone_code": "GATE_IN_POL",
                "title": "Container Gated In",
                "location": "Hazira Terminal",
                "event_time": datetime.now(UTC).isoformat(),
                "is_actual": True,
            },
            headers=ops_h,
        ).status_code
        == 201
    )

    # Customs updates clearance status to CLEARED -> reflected on tracking endpoint
    c_upd = client.patch(
        f"/api/v1/customs/shipments/{ship_id}",
        json={"clearance_status": "CLEARED", "leo_number": "LEO-778899", "shipping_bill_number": "SB-445566"},
        headers=customs_h,
    )
    assert c_upd.status_code == 200
    tracking = client.get(f"/api/v1/shipments/{ship_id}/tracking", headers=cust_h).json()
    assert tracking["customs_clearance_status"] == "CLEARED"

    # Docs issues official HBL -> notifies Customer
    doc = client.post(
        "/api/v1/documents",
        json={"shipment_id": ship_id, "doc_type": "HOUSE_BL", "document_number": "HBL-9001", "structured_data": {"bl_number": "HBL-9001"}},
        headers=docs_h,
    ).json()
    assert client.post(f"/api/v1/documents/{doc['id']}/approve", headers=ops_h).status_code == 200
    assert (
        client.post(
            f"/api/v1/documents/{doc['id']}/issue",
            json={"document_number": "HBL-9001", "signed_by_name": "Auth Signatory", "customer_visible": True},
            headers=docs_h,
        ).status_code
        == 200
    )

    # Accounts issues invoice -> notifies Customer
    inv = client.post(
        "/api/v1/finance/invoices",
        json={
            "shipment_id": ship_id,
            "currency_code": "INR",
            "fx_rate_to_inr": "1.000000",
            "issue_date": str(today),
            "due_date": str(today + timedelta(days=15)),
            "items": [{"description": "Ocean Freight Export", "sac_code": "9965", "quantity": "1", "unit_price": "50000.00", "tax_rate_percent": "18.000"}],
        },
        headers=acc_h,
    ).json()
    assert client.post(f"/api/v1/finance/invoices/{inv['id']}/issue", headers=acc_h).status_code == 200

    cust_titles = [n["title"] for n in client.get("/api/v1/notifications", headers=cust_h).json()]
    assert any("Booking Confirmed" in t for t in cust_titles)
    assert any("Shipment Update" in t for t in cust_titles)
    assert any("Document Issued" in t for t in cust_titles)
    assert any("Invoice Issued" in t for t in cust_titles)


def test_live_uvicorn_http_lifecycle(tmp_path: Path):
    """Spawn an actual uvicorn backend subprocess and verify end-to-end HTTP requests over TCP."""
    port = _free_port()
    db_file = tmp_path / "live_test.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    backend_dir = Path(__file__).resolve().parents[1]

    env = os.environ.copy()
    for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(proxy_var, None)
    env.update(
        {
            "ENVIRONMENT": "development",
            "DATABASE_URL": f"sqlite+pysqlite:///{db_file.as_posix()}",
            "STORAGE_BACKEND": "local",
            "LOCAL_STORAGE_DIR": str(storage_dir),
            "JWT_SECRET_KEY": "TEST_LIVE_SERVER_SECRET_KEY_AT_LEAST_32_BYTES",
            "ALLOW_DEV_SEED": "false",
            "BOOTSTRAP_ADMIN_EMAIL": "live.admin@vyaara.example.com",
            "BOOTSTRAP_ADMIN_PASSWORD": "LiveAdminPass#2026!",
            "BOOTSTRAP_ADMIN_NAME": "Live Admin",
        }
    )

    # Create tables before uvicorn boots so lifespan bootstrap_system_data creates the Super Admin cleanly
    init_code = (
        "import app.models; "
        "from app.core.config import get_settings; "
        "from app.core.database import Base, build_engine; "
        "Base.metadata.create_all(bind=build_engine(get_settings().database_url))"
    )
    subprocess.run([sys.executable, "-c", init_code], cwd=str(backend_dir), env=env, check=True)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(backend_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base_url, timeout=10.0, trust_env=False) as http:
            ready = False
            last_status = None
            for _ in range(40):
                try:
                    resp = http.get("/health")
                    last_status = resp.status_code
                    if resp.status_code == 200:
                        ready = True
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            assert ready, f"Live uvicorn server failed to become healthy within 10s (last_status={last_status})"

            admin_login = http.post(
                "/api/v1/auth/login",
                json={"email": "live.admin@vyaara.example.com", "password": "LiveAdminPass#2026!"},
            )
            assert admin_login.status_code == 200, admin_login.text
            admin_h = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

            # Configure company, ports, carrier, FX, rate card via real HTTP
            assert (
                http.put(
                    "/api/v1/settings/company",
                    json={
                        "legal_name": "Vyaara Live HTTP Logistics",
                        "registered_address": "Surat Textile Ring Road",
                        "city": "Surat",
                        "state": "Gujarat",
                        "country_code": "IN",
                    },
                    headers=admin_h,
                ).status_code
                == 200
            )
            pol = http.post(
                "/api/v1/master/ports",
                json={"unlocode": "INHZR", "name": "Hazira Port", "city": "Surat", "state": "Gujarat", "country_code": "IN"},
                headers=admin_h,
            ).json()
            pod = http.post(
                "/api/v1/master/ports",
                json={"unlocode": "AEJEA", "name": "Jebel Ali", "city": "Dubai", "state": "Dubai", "country_code": "AE"},
                headers=admin_h,
            ).json()
            carrier = http.post(
                "/api/v1/master/carriers",
                json={"scac_code": "MAEU", "name": "Maersk Line", "carrier_type": "SEA_LINE"},
                headers=admin_h,
            ).json()

            today = date.today()
            http.post(
                "/api/v1/master/exchange-rates",
                json={
                    "base_currency": "USD",
                    "quote_currency": "INR",
                    "rate": "84.50",
                    "source": "Verified Bank Rate",
                    "valid_from": str(today - timedelta(days=1)),
                    "valid_to": str(today + timedelta(days=30)),
                },
                headers=admin_h,
            )
            http.post(
                "/api/v1/rates",
                json={
                    "rate_code": "LIVE-HZR-JEA",
                    "source_type": "CARRIER",
                    "source_name": "Maersk Line",
                    "carrier_id": carrier["id"],
                    "origin_port_id": pol["id"],
                    "destination_port_id": pod["id"],
                    "currency_code": "USD",
                    "valid_from": str(today - timedelta(days=1)),
                    "valid_to": str(today + timedelta(days=30)),
                    "components": [
                        {"charge_code": "OFT", "charge_name": "Ocean Freight", "category": "FREIGHT", "calc_basis": "PER_CONTAINER", "unit_rate": "500.00", "currency_code": "USD"},
                        {"charge_code": "OTHC", "charge_name": "Origin THC", "category": "ORIGIN", "calc_basis": "PER_CONTAINER", "unit_rate": "9000.00", "currency_code": "INR", "tax_rate_percent": "18.000"},
                        {"charge_code": "DOC", "charge_name": "Documentation", "category": "DOCUMENTATION", "calc_basis": "PER_SHIPMENT", "unit_rate": "3000.00", "currency_code": "INR"},
                        {"charge_code": "CUS", "charge_name": "Customs", "category": "CUSTOMS", "calc_basis": "PER_SHIPMENT", "unit_rate": "4000.00", "currency_code": "INR"},
                    ],
                },
                headers=admin_h,
            )

            # Customer app registration -> enquiry -> quote -> accept -> booking confirm -> tracking
            reg = http.post(
                "/api/v1/auth/register-customer",
                json={
                    "company_legal_name": "Live Exporter Pvt Ltd",
                    "full_name": "Meera Shah",
                    "email": "meera@live-exporter.example.com",
                    "password": "StrongPass#2026!",
                },
                headers={"X-Client-Type": "mobile"},
            )
            assert reg.status_code == 201
            cust_h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            enq = http.post(
                "/api/v1/enquiries",
                json={
                    "shipper_name": "Live Exporter Pvt Ltd",
                    "consignee_name": "Dubai Buyer LLC",
                    "origin_city": "Surat",
                    "origin_port_id": pol["id"],
                    "destination_city": "Dubai",
                    "destination_port_id": pod["id"],
                    "cargo_description": "Textile garments",
                    "package_count": 10,
                    "gross_weight_kg": "5000.00",
                    "net_weight_kg": "4800.00",
                    "container_type": "20GP",
                    "container_count": 1,
                    "incoterm": "CFR",
                },
                headers=cust_h,
            ).json()

            q = http.post(
                "/api/v1/quotations/calculate",
                json={
                    "enquiry_id": enq["id"],
                    "origin_port_id": pol["id"],
                    "destination_port_id": pod["id"],
                    "quote_currency": "INR",
                    "markup_percent": "10.00",
                    "valid_until": str(today + timedelta(days=10)),
                },
                headers=admin_h,
            ).json()
            assert http.post(f"/api/v1/quotations/{q['id']}/send", headers=admin_h).status_code == 200
            assert http.post(f"/api/v1/quotations/{q['id']}/decision", json={"decision": "ACCEPTED"}, headers=cust_h).status_code == 200

            bk = http.post("/api/v1/bookings", json={"quotation_id": q["id"]}, headers=admin_h).json()
            ship = http.post(
                f"/api/v1/bookings/{bk['id']}/confirm",
                json={"carrier_id": carrier["id"], "carrier_booking_ref": "MAEU-LIVE-1"},
                headers=admin_h,
            ).json()

            track = http.get(f"/api/v1/shipments/{ship['id']}/tracking", headers=cust_h)
            assert track.status_code == 200
            assert track.json()["shipment_reference"] == ship["shipment_reference"]
            assert track.json()["carrier_api_state"] == "PENDING_AUTHORIZED_CARRIER_API_CREDENTIALS"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
