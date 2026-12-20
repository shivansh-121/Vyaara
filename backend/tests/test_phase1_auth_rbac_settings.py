"""Phase 1 tests: Auth, RBAC enforcement, session revocation, lockout, password reset, company config, audit logs."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.crm import Customer
from tests.conftest import auth_headers, create_test_user


def test_health_and_unconfigured_company_defaults(client: TestClient, db_session: Session):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "vyaara_http_requests_total" in metrics.text

    create_test_user(db_session, email="admin@test.example.com", full_name="Admin User", role_code="SUPER_ADMIN")
    headers = auth_headers(client, "admin@test.example.com")

    company = client.get("/api/v1/settings/company", headers=headers)
    assert company.status_code == 200
    data = company.json()
    # Must never ship with fictional company defaults
    assert data["is_configured"] is False
    assert data["legal_name"] is None
    assert data["gstin"] is None
    assert data["iec_code"] is None


def test_company_settings_update_and_audit_log(client: TestClient, db_session: Session):
    create_test_user(db_session, email="admin@test.example.com", full_name="Admin User", role_code="COMPANY_ADMIN")
    headers = auth_headers(client, "admin@test.example.com")

    payload = {
        "legal_name": "Surat Maritime Logistics Pvt Ltd",
        "trade_name": "Surat Maritime",
        "registered_address": "101 Ring Road, Surat, Gujarat",
        "city": "Surat",
        "state": "Gujarat",
        "country_code": "IN",
        "gstin": "24AABCS1429B1Z5",
        "iec_code": "0512345678",
        "pan": "AABCS1429B",
        "bank_name": "HDFC Bank",
        "bank_account_name": "Surat Maritime Logistics Pvt Ltd",
        "bank_account_number": "50200012345678",
        "bank_ifsc": "HDFC0000101",
        "default_currency_code": "INR",
        "supported_currencies": ["INR", "USD", "AED"],
        "quotation_prefix": "SML-QT-",
        "invoice_prefix": "SML-INV-",
        "shipment_prefix": "SML-SHP-",
        "booking_prefix": "SML-BKG-",
        "enquiry_prefix": "SML-ENQ-",
        "default_rounding_mode": "ROUND_HALF_UP",
        "default_payment_terms": "100% against BL copy",
        "min_margin_percent": "8.000",
        "approval_amount_threshold": "500000.00",
    }
    resp = client.put("/api/v1/settings/company", json=payload, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_configured"] is True
    assert resp.json()["gstin"] == "24AABCS1429B1Z5"

    logs = client.get("/api/v1/audit-logs?entity_type=company", headers=headers)
    assert logs.status_code == 200
    assert any(row["action"] == "COMPANY_SETTINGS_UPDATED" for row in logs.json())


def test_rbac_enforcement_denies_unauthorized_roles(client: TestClient, db_session: Session):
    cust = Customer(customer_code="CUST-001", legal_name="Alpha Fabrics Pvt Ltd", country_code="IN")
    db_session.add(cust)
    db_session.flush()
    create_test_user(
        db_session,
        email="cust@alpha.example.com",
        full_name="Alpha Exporter",
        role_code="CUSTOMER",
        customer=cust,
    )
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales Exec", role_code="SALES_EXEC")

    cust_headers = auth_headers(client, "cust@alpha.example.com")
    sales_headers = auth_headers(client, "sales@vyaara.example.com")

    # Customer cannot read system settings or audit logs or users
    assert client.get("/api/v1/settings/company", headers=cust_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=cust_headers).status_code == 403
    assert client.get("/api/v1/users", headers=cust_headers).status_code == 403

    # Sales cannot write system settings or create users
    assert client.put("/api/v1/settings/company", json={}, headers=sales_headers).status_code in (403, 422)
    create_user_resp = client.post(
        "/api/v1/users",
        json={
            "email": "hack@test.example.com",
            "full_name": "Unauthorized",
            "password": "StrongPass#2026!",
            "role_codes": ["SUPER_ADMIN"],
        },
        headers=sales_headers,
    )
    assert create_user_resp.status_code == 403


def test_login_lockout_session_refresh_logout_and_password_reset(client: TestClient, db_session: Session):
    create_test_user(db_session, email="ops@vyaara.example.com", full_name="Ops Manager", role_code="OPERATIONS_MANAGER")

    # 5 failed logins trigger lockout
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": "ops@vyaara.example.com", "password": "WrongPassword1!"})
        assert r.status_code == 401

    locked = client.post("/api/v1/auth/login", json={"email": "ops@vyaara.example.com", "password": "StrongPass#2026!"})
    assert locked.status_code == 403
    assert locked.json()["detail"]["code"] == "ACCOUNT_LOCKED"

    # Password reset unlocks & revokes old sessions
    reset_req = client.post("/api/v1/auth/password-reset/request", json={"email": "ops@vyaara.example.com"})
    assert reset_req.status_code == 200
    reset_token = reset_req.json()["reset_token_preview"]
    assert reset_token is not None

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "NewStrongPass#2026!"},
    )
    assert confirm.status_code == 200

    # Login succeeds with new password
    login_resp = client.post(
        "/api/v1/auth/login", json={"email": "ops@vyaara.example.com", "password": "NewStrongPass#2026!"}
    )
    assert login_resp.status_code == 200
    access = login_resp.json()["access_token"]
    refresh = login_resp.json()["refresh_token"]

    # Refresh rotates token
    csrf = client.cookies.get("vyaara_csrf_token")
    ref_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh},
        headers={"X-CSRF-Token": csrf},
    )
    assert ref_resp.status_code == 200
    new_access = ref_resp.json()["access_token"]
    # Old refresh token can no longer be reused
    csrf = client.cookies.get("vyaara_csrf_token")
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 401
    )

    # Logout revokes current session immediately
    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401
    # Original session token was rotated/revoked too
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code == 401
