"""Phase 7 tests: AI triage & human review, reports, worker expiry checks, DB constraints, and production safety."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.outbox import enqueue_outbox
from app.models.crm import Customer
from app.models.master import Port
from app.models.pricing import RateCard
from app.models.governance import OutboxEvent
from app.workers.runner import process_outbox_once, run_periodic_checks_once
from tests.conftest import auth_headers, create_test_user


def test_ai_triage_review_gate_and_reports(client: TestClient, db_session: Session):
    create_test_user(db_session, email="admin@vyaara.example.com", full_name="Admin", role_code="SUPER_ADMIN")
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")

    admin_h = auth_headers(client, "admin@vyaara.example.com")
    sales_h = auth_headers(client, "sales@vyaara.example.com")

    triage = client.post(
        "/api/v1/ai/triage-enquiry",
        json={"raw_text": "Need export quote from Surat to Jebel Ali for 18500 kg HS 54075200 20GP FOB."},
        headers=sales_h,
    )
    assert triage.status_code == 201
    data = triage.json()
    assert data["review_status"] == "REVIEW_REQUIRED"
    assert data["extracted_fields"]["hs_code"] == "54075200"
    assert data["extracted_fields"]["incoterm"] == "FOB"
    assert data["extracted_fields"]["container_type"] == "20GP"

    reviewed = client.post(
        f"/api/v1/ai/extractions/{data['id']}/review",
        json={"decision": "APPROVED_BY_HUMAN"},
        headers=sales_h,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "APPROVED_BY_HUMAN"

    dash = client.get("/api/v1/reports/dashboard", headers=admin_h)
    assert dash.status_code == 200
    assert "net_revenue_inr" in dash.json()


def test_database_constraints_and_production_safety(client: TestClient, db_session: Session):
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    sales_h = auth_headers(client, "sales@vyaara.example.com")

    cust = Customer(customer_code="C-NEG", legal_name="Constraint Test Co", country_code="IN")
    db_session.add(cust)
    db_session.commit()

    # Invalid net weight > gross weight rejected
    bad_enq = client.post(
        "/api/v1/enquiries",
        json={
            "customer_id": str(cust.id),
            "shipper_name": "Constraint Test Co",
            "consignee_name": "Dubai Buyer",
            "origin_city": "Surat",
            "destination_city": "Dubai",
            "cargo_description": "Fabrics",
            "package_count": 5,
            "gross_weight_kg": "100.00",
            "net_weight_kg": "150.00",
            "container_type": "20GP",
            "container_count": 1,
            "incoterm": "FOB",
        },
        headers=sales_h,
    )
    assert bad_enq.status_code == 422

    # Production environment refuses unsafe secret or dev seed
    unsafe = Settings(environment="production", jwt_secret_key="DEV_ONLY_UNSAFE_SECRET_CHANGE_BEFORE_PRODUCTION_32BYTES")
    with pytest.raises(RuntimeError):
        unsafe.assert_production_safety()

    unsafe_seed = Settings(
        environment="production",
        jwt_secret_key="A_REAL_PRODUCTION_KEY_WITH_HIGH_ENTROPY_64_CHARS_LONG_XYZ123",
        allow_dev_seed=True,
    )
    with pytest.raises(RuntimeError):
        unsafe_seed.assert_production_safety()


def test_worker_rate_expiry_notification(db_session: Session, monkeypatch):
    create_test_user(db_session, email="sales@vyaara.example.com", full_name="Sales", role_code="SALES_EXEC")
    pol = Port(unlocode="INHZR", name="Hazira", city="Surat", country_code="IN")
    pod = Port(unlocode="AEJEA", name="Jebel Ali", city="Dubai", country_code="AE")
    db_session.add_all([pol, pod])
    db_session.flush()

    today = date.today()
    db_session.add(
        RateCard(
            rate_code="EXPIRING-SOON-1",
            source_type="CARRIER",
            source_name="Test Line",
            origin_port_id=pol.id,
            destination_port_id=pod.id,
            currency_code="USD",
            valid_from=today - timedelta(days=10),
            valid_to=today + timedelta(days=2),
        )
    )
    db_session.commit()

    # Bind worker session factory cleanly to test session
    class _Ctx:
        def __enter__(self):
            return db_session
        def __exit__(self, *args):
            pass

    monkeypatch.setattr("app.workers.runner.SessionLocal", lambda: _Ctx())
    summary = run_periodic_checks_once()
    assert summary["expiring_rate_cards"] == 1


def test_worker_processes_durable_outbox_event(db_session: Session, monkeypatch):
    enqueue_outbox(
        db_session,
        event_type="EMAIL",
        payload={
            "to_email": "test@example.com",
            "subject": "Outbox Test",
            "body": "Durable delivery test",
            "entity_type": "test",
            "entity_id": "outbox-1",
        },
        dedupe_key="test-outbox-email",
    )
    db_session.commit()

    class _Ctx:
        def __enter__(self):
            return db_session

        def __exit__(self, *args):
            pass

    monkeypatch.setattr("app.workers.runner.SessionLocal", lambda: _Ctx())
    summary = process_outbox_once()
    assert summary["skipped"] == 1
    event = db_session.query(OutboxEvent).filter(OutboxEvent.dedupe_key == "test-outbox-email").one()
    assert event.status == "SKIPPED"
