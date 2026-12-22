"""Idempotent bootstrap for system roles, permissions, ISO reference tables, document templates, and unconfigured company record.

Never inserts fictional company legal details, fake rates, or commercial defaults.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import ALL_PERMISSIONS, ROLE_DEFINITIONS, ROLE_PERMISSION_MAP
from app.core.security import hash_password
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.document import DocumentTemplate
from app.models.master import CargoCategory, Company, Country, Currency

ISO_COUNTRIES = [
    ("IN", "India", "South Asia"),
    ("AE", "United Arab Emirates", "Middle East"),
    ("US", "United States", "North America"),
    ("SG", "Singapore", "Southeast Asia"),
    ("GB", "United Kingdom", "Europe"),
    ("DE", "Germany", "Europe"),
    ("SA", "Saudi Arabia", "Middle East"),
    ("OM", "Oman", "Middle East"),
    ("QA", "Qatar", "Middle East"),
    ("KW", "Kuwait", "Middle East"),
]

ISO_CURRENCIES = [
    ("INR", "Indian Rupee", "INR", 2),
    ("USD", "US Dollar", "USD", 2),
    ("AED", "UAE Dirham", "AED", 2),
    ("EUR", "Euro", "EUR", 2),
    ("GBP", "Pound Sterling", "GBP", 2),
    ("SGD", "Singapore Dollar", "SGD", 2),
]

STANDARD_CARGO_CATEGORIES = [
    ("TEXTILES", "Textiles, Fabrics & Garments", False, False, "Woven/knitted textiles, apparel, yarn"),
    ("DIAMOND_JEWELLERY_NON_HIGH_RISK", "Industrial Hardware & Machinery", False, False, "Engineering components, tools, machinery"),
    ("CHEMICALS_NON_DG", "Non-Hazardous Chemicals & Dyes", False, False, "Dyestuffs and intermediates requiring MSDS verification"),
    ("CHEMICALS_DG", "Dangerous Goods / IMDG Cargo", True, False, "Requires IMDG class, UN number, and carrier DG approval"),
    ("FOOD_AGRO", "Agro Commodities & Packaged Food", False, False, "Requires phytosanitary/FSSAI checks as applicable"),
    ("REFRIGERATED", "Temperature-Controlled / Reefer", False, True, "Requires reefer set-point and pre-trip inspection"),
    ("GENERAL_CARGO", "General Dry Cargo", False, False, "Standard palletized or cartoned commercial goods"),
]

APPROVED_DOCUMENT_TEMPLATE_SPECS = [
    {
        "doc_type": "COMMERCIAL_INVOICE",
        "template_code": "TPL-CI-EXPORT-V1",
        "title": "Export Commercial Invoice",
        "issuing_authority": "Exporter / Shipper (Prepared via ERP)",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Enquiry / Shipment / Verified Customer Master",
        "required_fields": ["invoice_number", "shipper_name", "consignee_name", "hs_code", "incoterm", "cargo_value", "currency"],
        "validation_rules": {"require_iec": True, "require_hs_code": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "PACKING_LIST",
        "template_code": "TPL-PL-EXPORT-V1",
        "title": "Export Packing List",
        "issuing_authority": "Exporter / Shipper (Prepared via ERP)",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Shipment / Container Weights & Packages",
        "required_fields": ["total_packages", "gross_weight_kg", "net_weight_kg", "volume_cbm", "container_numbers"],
        "validation_rules": {"gross_gte_net": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "SHIPPING_INSTRUCTIONS",
        "template_code": "TPL-SI-SEA-V1",
        "title": "Carrier Shipping Instructions (SI)",
        "issuing_authority": "Freight Forwarder",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Shipment / Booking / Containers",
        "required_fields": ["carrier_booking_ref", "pol", "pod", "shipper_name", "consignee_name", "container_numbers", "seal_numbers"],
        "validation_rules": {"require_booking_ref": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "SHIPPING_BILL_SUPPORT",
        "template_code": "TPL-SB-SUPPORT-V1",
        "title": "Shipping Bill Supporting Checklist & Summary",
        "issuing_authority": "Customs Coordinator / CHA Preparation",
        "responsible_role": "CUSTOMS_COORDINATOR",
        "data_source": "Customs Record + Commercial Invoice + Packing List",
        "required_fields": ["iec_number", "ad_code", "hs_code", "fob_value", "pol", "pod"],
        "validation_rules": {"require_iec_verified": True},
        "requires_approval": True,
        "requires_signature": False,
    },
    {
        "doc_type": "HOUSE_BL",
        "template_code": "TPL-HBL-SEA-V1",
        "title": "House Bill of Lading (Draft / Controlled Issue)",
        "issuing_authority": "Freight Forwarder (Authorized Signatory Only)",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Shipment + Containers + Verified SI",
        "required_fields": ["bl_number", "shipper_name", "consignee_name", "vessel_name", "voyage_number", "container_numbers", "seal_numbers"],
        "validation_rules": {"watermark_until_officially_issued": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "MASTER_BL",
        "template_code": "TPL-MBL-CARRIER-V1",
        "title": "Master Bill of Lading (Carrier Issued Record)",
        "issuing_authority": "Shipping Line / Ocean Carrier",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Carrier Release Upload",
        "required_fields": ["mbl_number", "carrier_name", "vessel_name", "voyage_number"],
        "validation_rules": {"external_carrier_document": True},
        "requires_approval": True,
        "requires_signature": False,
    },
    {
        "doc_type": "CERTIFICATE_OF_ORIGIN",
        "template_code": "TPL-COO-V1",
        "title": "Certificate of Origin Workflow Packet",
        "issuing_authority": "Authorized Chamber of Commerce / DGFT e-CoO",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Commercial Invoice + HS Code + Origin Declaration",
        "required_fields": ["hs_code", "origin_country", "shipper_name", "consignee_name"],
        "validation_rules": {"external_chamber_issue": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "VGM_DECLARATION",
        "template_code": "TPL-VGM-SOLAS-V1",
        "title": "SOLAS Verified Gross Mass (VGM) Declaration",
        "issuing_authority": "Shipper / Authorized Forwarder",
        "responsible_role": "OPERATIONS_MANAGER",
        "data_source": "Container Tare + Cargo Gross Weight",
        "required_fields": ["container_number", "vgm_weight_kg", "method", "authorized_signatory"],
        "validation_rules": {"vgm_positive": True},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "BOOKING_CONFIRMATION",
        "template_code": "TPL-BKG-CONF-V1",
        "title": "Shipment Booking Confirmation",
        "issuing_authority": "Carrier / Forwarder Operations",
        "responsible_role": "OPERATIONS_MANAGER",
        "data_source": "Confirmed Booking Record",
        "required_fields": ["booking_number", "carrier_booking_ref", "pol", "pod", "etd"],
        "validation_rules": {"require_confirmed_booking": True},
        "requires_approval": True,
        "requires_signature": False,
    },
    {
        "doc_type": "CARGO_MANIFEST",
        "template_code": "TPL-MAN-SEA-V1",
        "title": "Export Cargo Manifest",
        "issuing_authority": "Freight Forwarder Operations",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Shipment + Containers",
        "required_fields": ["vessel_name", "voyage_number", "container_numbers", "total_packages"],
        "validation_rules": {},
        "requires_approval": True,
        "requires_signature": True,
    },
    {
        "doc_type": "INSURANCE_CERTIFICATE",
        "template_code": "TPL-INS-V1",
        "title": "Marine Cargo Insurance Certificate Record",
        "issuing_authority": "Authorized Marine Insurer",
        "responsible_role": "DOCUMENTATION_EXEC",
        "data_source": "Insurer Policy Upload",
        "required_fields": ["policy_number", "insured_value", "currency"],
        "validation_rules": {"external_insurer_document": True},
        "requires_approval": True,
        "requires_signature": False,
    },
    {
        "doc_type": "E_WAY_BILL",
        "template_code": "TPL-EWB-IN-V1",
        "title": "India GST E-Way Bill Record",
        "issuing_authority": "NIC GST E-Way Bill Portal",
        "responsible_role": "CUSTOMS_COORDINATOR",
        "data_source": "Domestic Inland Movement Filing",
        "required_fields": ["eway_bill_number", "transporter_id", "vehicle_number"],
        "validation_rules": {"external_gst_portal": True},
        "requires_approval": False,
        "requires_signature": False,
    },
    {
        "doc_type": "CUSTOMS_SUPPORTING",
        "template_code": "TPL-CUST-SUP-V1",
        "title": "Customs Supporting Document Packet",
        "issuing_authority": "Customs Coordinator / Shipper",
        "responsible_role": "CUSTOMS_COORDINATOR",
        "data_source": "Customs Record + Attachments",
        "required_fields": ["shipment_reference"],
        "validation_rules": {},
        "requires_approval": False,
        "requires_signature": False,
    },
    {
        "doc_type": "PROOF_OF_DELIVERY",
        "template_code": "TPL-POD-V1",
        "title": "Destination Proof of Delivery",
        "issuing_authority": "Destination Agent / Consignee",
        "responsible_role": "OPERATIONS_MANAGER",
        "data_source": "Signed Delivery Receipt",
        "required_fields": ["delivered_at", "receiver_name"],
        "validation_rules": {},
        "requires_approval": True,
        "requires_signature": True,
    },
]


def bootstrap_system_data(db: Session) -> None:
    """Ensure mandatory system roles, permissions, ISO reference rows, and unconfigured company singleton exist."""
    # Permissions
    existing_perms = {p.code: p for p in db.scalars(select(Permission)).all()}
    for code, module, desc in ALL_PERMISSIONS:
        if code not in existing_perms:
            perm = Permission(code=code, module=module, description=desc)
            db.add(perm)
            existing_perms[code] = perm
    db.flush()

    # Roles & role-permission mappings
    existing_roles = {r.code: r for r in db.scalars(select(Role)).all()}
    for code, (name, desc) in ROLE_DEFINITIONS.items():
        if code not in existing_roles:
            role = Role(code=code, name=name, description=desc, is_system=True)
            db.add(role)
            existing_roles[code] = role
    db.flush()

    for role_code, perm_codes in ROLE_PERMISSION_MAP.items():
        role = existing_roles[role_code]
        current_links = {
            rp.permission_id
            for rp in db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
        }
        for pcode in perm_codes:
            perm = existing_perms[pcode]
            if perm.id not in current_links:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    # Countries & Currencies (ISO standards only)
    existing_countries = set(db.scalars(select(Country.code)).all())
    for code, name, region in ISO_COUNTRIES:
        if code not in existing_countries:
            db.add(Country(code=code, name=name, region=region, is_active=True))

    existing_currencies = set(db.scalars(select(Currency.code)).all())
    for code, name, symbol, minor_units in ISO_CURRENCIES:
        if code not in existing_currencies:
            db.add(Currency(code=code, name=name, symbol=symbol, minor_units=minor_units, is_active=True))
    db.flush()

    # Standard Cargo Categories
    existing_cats = set(db.scalars(select(CargoCategory.code)).all())
    for code, name, dg, temp, desc in STANDARD_CARGO_CATEGORIES:
        if code not in existing_cats:
            db.add(
                CargoCategory(
                    code=code,
                    name=name,
                    requires_dg_check=dg,
                    requires_temp_control=temp,
                    description=desc,
                    is_active=True,
                )
            )

    # Approved Document Templates registry
    existing_tpls = set(db.scalars(select(DocumentTemplate.template_code)).all())
    for spec in APPROVED_DOCUMENT_TEMPLATE_SPECS:
        if spec["template_code"] not in existing_tpls:
            db.add(DocumentTemplate(**spec, version=1, is_active=True))

    # Singleton Company configuration row (intentionally unconfigured until admin sets real legal info)
    company = db.scalars(select(Company)).first()
    if company is None:
        db.add(
            Company(
                country_code="IN",
                default_currency_code="INR",
                supported_currencies=["INR", "USD", "AED"],
                is_configured=False,
            )
        )

    # Optional env-configured initial Super Administrator (only when explicitly supplied)
    settings = get_settings()
    if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
        email = settings.bootstrap_admin_email.strip().lower()
        existing_admin = db.scalar(select(User).where(User.email == email))
        if existing_admin is None:
            admin = User(
                email=email,
                full_name=settings.bootstrap_admin_name or "System Administrator",
                password_hash=hash_password(settings.bootstrap_admin_password),
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            db.flush()
            db.add(UserRole(user_id=admin.id, role_id=existing_roles["SUPER_ADMIN"].id))

    # Auto-seed major real-world India & UAE sea ports (idempotent, safe in production)
    from app.models.master import Port

    default_ports = [
        ("INHZR", "Hazira Port (Adani Hazira)", "Surat", "IN", True, False),
        ("INNSA", "Nhava Sheva (JNPT)", "Navi Mumbai", "IN", True, False),
        ("INMUN", "Mundra Port", "Mundra", "IN", True, False),
        ("INMAA", "Chennai Port", "Chennai", "IN", True, False),
        ("INCCU", "Kolkata Port (SMP)", "Kolkata", "IN", True, False),
        ("INCOK", "Cochin Port", "Kochi", "IN", True, False),
        ("AEJEA", "Jebel Ali Port", "Dubai", "AE", False, True),
        ("AEAUH", "Khalifa Port", "Abu Dhabi", "AE", False, True),
        ("AESHJ", "Port Khalid", "Sharjah", "AE", False, True),
        ("AEDXB", "Port Rashid", "Dubai", "AE", False, True),
    ]
    existing_codes = {p.unlocode for p in db.scalars(select(Port)).all()}
    for unlocode, name, city, country_code, is_pol, is_pod in default_ports:
        if unlocode not in existing_codes:
            db.add(
                Port(
                    unlocode=unlocode,
                    name=name,
                    city=city,
                    country_code=country_code,
                    is_pol=is_pol,
                    is_pod=is_pod,
                    is_active=True,
                )
            )

    db.commit()
