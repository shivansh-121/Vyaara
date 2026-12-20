"""Strictly separated development test data seeder.

NEVER run in production. Every commercial record is explicitly tagged with is_test_data=True
and prefixed with '[DEV TEST DATA]' so it can never be mistaken for real carrier tariffs or real company records.
"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.bootstrap import bootstrap_system_data
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.rbac import ROLE_DEFINITIONS
from app.core.security import hash_password
from app.models.auth import Role, User, UserRole
from app.models.crm import Customer, CustomerContact
from app.models.master import Carrier, Company, ExchangeRate, HSCode, Port, Vendor
from app.models.pricing import RateCard, RateComponent


def run_dev_seed(db: Session) -> None:
    settings = get_settings()
    if settings.environment in {"production", "staging"} or not settings.allow_dev_seed:
        raise RuntimeError(
            "Refusing to run dev seed: requires ALLOW_DEV_SEED=true and non-production ENVIRONMENT."
        )

    bootstrap_system_data(db)

    # Configure non-production test operator company profile (clearly tagged as TEST)
    company = db.scalars(select(Company)).first()
    if company and not company.is_configured:
        company.legal_name = "[DEV TEST DATA] Vyaara Test Logistics Pvt. Ltd."
        company.trade_name = "[DEV TEST DATA] Vyaara Freight"
        company.registered_address = "[DEV TEST DATA] Ring Road, Surat, Gujarat - 395002 (TEST ONLY)"
        company.city = "Surat"
        company.state = "Gujarat"
        company.country_code = "IN"
        company.gstin = "24AAACT0000T1Z5"
        company.iec_code = "0000000001"
        company.pan = "AAACT0000T"
        company.bank_name = "[DEV TEST DATA] Sample Bank"
        company.bank_account_name = "[DEV TEST DATA] Vyaara Test Logistics"
        company.bank_account_number = "000000000000"
        company.bank_ifsc = "TEST0000001"
        company.default_currency_code = "INR"
        company.default_payment_terms = "[DEV TEST DATA] 100% against BL copy (Test Environment)"
        company.min_margin_percent = Decimal("8.000")
        company.approval_amount_threshold = Decimal("500000.00")
        company.is_configured = True

    # Ports (UN/LOCODE master references)
    ports_data = [
        ("INHZR", "Hazira Port (Adani Hazira)", "Surat", "Gujarat", "IN", "SEA"),
        ("INMUN", "Mundra Port", "Mundra", "Gujarat", "IN", "SEA"),
        ("INNSA", "Nhava Sheva (JNPT)", "Navi Mumbai", "Maharashtra", "IN", "SEA"),
        ("AEJEA", "Jebel Ali Port", "Dubai", "Dubai", "AE", "SEA"),
    ]
    ports = {}
    for code, name, city, state, ctry, ptype in ports_data:
        p = db.scalar(select(Port).where(Port.unlocode == code))
        if p is None:
            p = Port(unlocode=code, name=name, city=city, state=state, country_code=ctry, port_type=ptype)
            db.add(p)
            db.flush()
        ports[code] = p

    # Sample Carrier & Vendor (explicitly marked test data)
    carrier = db.scalar(select(Carrier).where(Carrier.name == "[DEV TEST DATA] Sample Ocean Line"))
    if carrier is None:
        carrier = Carrier(
            scac_code="TEST",
            name="[DEV TEST DATA] Sample Ocean Line",
            carrier_type="SEA_LINE",
            api_integration_status="PENDING_AUTHORIZED_CREDENTIALS",
        )
        db.add(carrier)
        db.flush()

    vendor = db.scalar(select(Vendor).where(Vendor.vendor_code == "VND-TEST-CHA"))
    if vendor is None:
        vendor = Vendor(
            vendor_code="VND-TEST-CHA",
            legal_name="[DEV TEST DATA] Surat Test CHA & Transport",
            vendor_type="CHA",
            email="test-cha@vyaara-dev.example.com",
            currency_code="INR",
            is_test_data=True,
        )
        db.add(vendor)
        db.flush()

    # Sample HS Code
    if db.scalar(select(HSCode).where(HSCode.code == "54075200")) is None:
        db.add(
            HSCode(
                code="54075200",
                description="[DEV TEST DATA] Woven fabrics of synthetic filament yarn, dyed",
                chapter="54",
                export_policy_note="Free (verify RoDTEP & GST LUT status before export)",
                requires_license=False,
                gst_rate_percent=Decimal("5.000"),
            )
        )

    # Test FX rates (explicitly marked test data)
    today = date.today()
    if db.scalar(select(ExchangeRate).where(ExchangeRate.base_currency == "USD", ExchangeRate.quote_currency == "INR")) is None:
        db.add(
            ExchangeRate(
                base_currency="USD",
                quote_currency="INR",
                rate=Decimal("84.500000"),
                source="[DEV TEST DATA] Synthetic Test FX Rate - DO NOT USE IN PROD",
                valid_from=today - timedelta(days=1),
                valid_to=today + timedelta(days=30),
                is_test_data=True,
            )
        )
    if db.scalar(select(ExchangeRate).where(ExchangeRate.base_currency == "AED", ExchangeRate.quote_currency == "INR")) is None:
        db.add(
            ExchangeRate(
                base_currency="AED",
                quote_currency="INR",
                rate=Decimal("23.000000"),
                source="[DEV TEST DATA] Synthetic Test FX Rate - DO NOT USE IN PROD",
                valid_from=today - timedelta(days=1),
                valid_to=today + timedelta(days=30),
                is_test_data=True,
            )
        )

    # Test Customer
    customer = db.scalar(select(Customer).where(Customer.customer_code == "CUST-TEST-001"))
    if customer is None:
        customer = Customer(
            customer_code="CUST-TEST-001",
            legal_name="[DEV TEST DATA] Surat Synthetic Textiles Exporter",
            gstin="24AAACT1111T1Z5",
            iec_code="0512345678",
            billing_address="[DEV TEST DATA] Textile Market, Surat",
            city="Surat",
            state="Gujarat",
            country_code="IN",
            default_currency_code="INR",
            kyc_status="VERIFIED",
            is_test_data=True,
        )
        db.add(customer)
        db.flush()
        db.add(
            CustomerContact(
                customer_id=customer.id,
                full_name="Test Exporter Contact",
                email="customer.test@vyaara-dev.example.com",
                phone="+910000000000",
                is_primary=True,
            )
        )

    # Dev staff & customer accounts (dev-only test credentials)
    roles = {r.code: r for r in db.scalars(select(Role)).all()}
    dev_users = [
        ("admin@vyaara-dev.example.com", "Dev Super Admin", "SUPER_ADMIN", None),
        ("ops@vyaara-dev.example.com", "Dev Operations Manager", "OPERATIONS_MANAGER", None),
        ("sales@vyaara-dev.example.com", "Dev Sales Executive", "SALES_EXEC", None),
        ("docs@vyaara-dev.example.com", "Dev Documentation Exec", "DOCUMENTATION_EXEC", None),
        ("customs@vyaara-dev.example.com", "Dev Customs Coordinator", "CUSTOMS_COORDINATOR", None),
        ("accounts@vyaara-dev.example.com", "Dev Accounts Executive", "ACCOUNTS_EXEC", None),
        ("customer.test@vyaara-dev.example.com", "Dev Customer Exporter", "CUSTOMER", customer.id),
    ]
    for email, name, rcode, cid in dev_users:
        if db.scalar(select(User).where(User.email == email)) is None:
            u = User(
                email=email,
                full_name=f"[DEV TEST DATA] {name}",
                password_hash=hash_password("DevTestPass#2026!"),
                is_active=True,
                is_verified=True,
                customer_id=cid,
            )
            db.add(u)
            db.flush()
            if rcode in ROLE_DEFINITIONS:
                db.add(UserRole(user_id=u.id, role_id=roles[rcode].id))

    # Clearly flagged synthetic test rate card for Hazira -> Jebel Ali 20GP
    if db.scalar(select(RateCard).where(RateCard.rate_code == "TEST-INHZR-AEJEA-20GP")) is None:
        rc = RateCard(
            rate_code="TEST-INHZR-AEJEA-20GP",
            source_type="CARRIER",
            source_name="[DEV TEST DATA] Synthetic Carrier Tariff (DO NOT USE FOR COMMERCIAL QUOTES)",
            carrier_id=carrier.id,
            origin_port_id=ports["INHZR"].id,
            destination_port_id=ports["AEJEA"].id,
            transport_mode="SEA",
            shipment_type="FCL",
            container_type="20GP",
            currency_code="USD",
            valid_from=today - timedelta(days=1),
            valid_to=today + timedelta(days=30),
            conditions="[DEV TEST DATA] Synthetic fixture only.",
            is_test_data=True,
        )
        db.add(rc)
        db.flush()
        db.add_all(
            [
                RateComponent(
                    rate_card_id=rc.id,
                    charge_code="OFT",
                    charge_name="Ocean Freight (Test Fixture)",
                    category="FREIGHT",
                    calc_basis="PER_CONTAINER",
                    unit_rate=Decimal("450.000000"),
                    min_amount=Decimal("0.00"),
                    currency_code="USD",
                    tax_rate_percent=Decimal("0.000"),
                    is_estimated=False,
                    applicable_incoterms=["CFR", "CIF", "DAP", "DDP", "FOB"],
                    mandatory_for_incoterms=["CFR", "CIF", "DAP", "DDP"],
                ),
                RateComponent(
                    rate_card_id=rc.id,
                    charge_code="OTHC",
                    charge_name="Origin Terminal Handling (Test Fixture)",
                    category="ORIGIN",
                    calc_basis="PER_CONTAINER",
                    unit_rate=Decimal("9500.000000"),
                    min_amount=Decimal("0.00"),
                    currency_code="INR",
                    tax_rate_percent=Decimal("18.000"),
                    is_estimated=False,
                    applicable_incoterms=["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"],
                    mandatory_for_incoterms=["FOB", "CFR", "CIF", "DAP", "DDP"],
                ),
                RateComponent(
                    rate_card_id=rc.id,
                    charge_code="DOC",
                    charge_name="Export Documentation & BL Fee (Test Fixture)",
                    category="DOCUMENTATION",
                    calc_basis="PER_SHIPMENT",
                    unit_rate=Decimal("3500.000000"),
                    min_amount=Decimal("3500.00"),
                    currency_code="INR",
                    tax_rate_percent=Decimal("18.000"),
                    is_estimated=False,
                    applicable_incoterms=["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"],
                    mandatory_for_incoterms=["FOB", "CFR", "CIF", "DAP", "DDP"],
                ),
                RateComponent(
                    rate_card_id=rc.id,
                    charge_code="CUS",
                    charge_name="Export Customs Clearance (Test Fixture)",
                    category="CUSTOMS",
                    calc_basis="PER_SHIPMENT",
                    unit_rate=Decimal("4500.000000"),
                    min_amount=Decimal("4500.00"),
                    currency_code="INR",
                    tax_rate_percent=Decimal("18.000"),
                    is_estimated=False,
                    applicable_incoterms=["FCA", "FOB", "CFR", "CIF", "DAP", "DDP"],
                    mandatory_for_incoterms=["FOB", "CFR", "CIF", "DAP", "DDP"],
                ),
            ]
        )

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        run_dev_seed(session)
    print("Development test data seeded.")
