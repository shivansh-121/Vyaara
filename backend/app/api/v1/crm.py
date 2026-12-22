"""Customer Relationship Management, contacts, and KYC document endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.notifications import notify_customer_users, notify_roles
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.crm import Customer, CustomerContact, CustomerKycDocument
from app.schemas.crm import (
    CustomerContactCreate,
    CustomerContactOut,
    CustomerCreate,
    CustomerKycDocumentOut,
    CustomerOut,
    CustomerUpdate,
    KycVerificationDecision,
)

router = APIRouter(prefix="/customers", tags=["Customers & CRM"])


def _get_customer_or_404(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(
        select(Customer)
        .options(selectinload(Customer.contacts), selectinload(Customer.kyc_documents))
        .where(Customer.id == customer_id)
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    return customer


@router.get("", response_model=list[CustomerOut])
def list_customers(
    actor: AuthenticatedActor = Depends(require_permissions("customers:read")),
    db: Session = Depends(get_db),
) -> list[Customer]:
    stmt = (
        select(Customer)
        .options(selectinload(Customer.contacts), selectinload(Customer.kyc_documents))
        .order_by(Customer.created_at.desc())
    )
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Customer.id == actor.user.customer_id)
    return list(db.scalars(stmt).all())


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("customers:read")),
    db: Session = Depends(get_db),
) -> Customer:
    actor.ensure_customer_access(customer_id)
    return _get_customer_or_404(db, customer_id)


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    actor: AuthenticatedActor = Depends(require_permissions("customers:write")),
    db: Session = Depends(get_db),
) -> Customer:
    code = payload.customer_code.strip().upper()
    if db.scalar(select(Customer).where(Customer.customer_code == code)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Customer code '{code}' already exists.")

    customer = Customer(
        customer_code=code,
        legal_name=payload.legal_name.strip(),
        trade_name=payload.trade_name.strip() if payload.trade_name else None,
        gstin=payload.gstin,
        iec_code=payload.iec_code,
        pan=payload.pan,
        billing_address=payload.billing_address,
        city=payload.city,
        state=payload.state,
        country_code=payload.country_code.upper(),
        default_currency_code=payload.default_currency_code.upper(),
        credit_limit=payload.credit_limit,
        payment_terms_days=payload.payment_terms_days,
        commercial_conditions=payload.commercial_conditions,
        is_test_data=payload.is_test_data,
    )
    db.add(customer)
    db.flush()

    for c in payload.contacts:
        db.add(CustomerContact(customer_id=customer.id, **c.model_dump()))

    record_audit_log(
        db,
        action="CUSTOMER_CREATED",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"customer_code": code, "legal_name": customer.legal_name},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _get_customer_or_404(db, customer.id)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("customers:read")),
    db: Session = Depends(get_db),
) -> Customer:
    actor.ensure_customer_access(customer_id)
    if not actor.is_customer and not actor.has_permission("customers:write"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You lack required permissions for this operation.",
        )
    customer = _get_customer_or_404(db, customer_id)
    before = {"legal_name": customer.legal_name, "gstin": customer.gstin, "iec_code": customer.iec_code}
    updates = payload.model_dump(exclude_unset=True)
    # Customers cannot modify verified tax/export identifiers (GSTIN, DGFT IEC)
    if actor.is_customer:
        updates.pop("gstin", None)
        updates.pop("iec_code", None)
    for field, value in updates.items():
        setattr(customer, field, value)
    if actor.is_customer and updates.get("primary_contact_name"):
        actor.user.full_name = str(updates["primary_contact_name"]).strip()

    record_audit_log(
        db,
        action="CUSTOMER_UPDATED",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state=before,
        after_state={"legal_name": customer.legal_name, "gstin": customer.gstin, "iec_code": customer.iec_code},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _get_customer_or_404(db, customer.id)


@router.post("/{customer_id}/contacts", response_model=CustomerContactOut, status_code=status.HTTP_201_CREATED)
def add_customer_contact(
    customer_id: uuid.UUID,
    payload: CustomerContactCreate,
    actor: AuthenticatedActor = Depends(require_permissions("customers:write")),
    db: Session = Depends(get_db),
) -> CustomerContact:
    _get_customer_or_404(db, customer_id)
    contact = CustomerContact(customer_id=customer_id, **payload.model_dump())
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@router.post("/{customer_id}/kyc-documents", response_model=CustomerKycDocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_kyc_document(
    customer_id: uuid.UUID,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:write")),
    db: Session = Depends(get_db),
) -> CustomerKycDocument:
    # Customers can upload their own KYC documents; staff with customers:write can also upload.
    if actor.is_customer:
        actor.ensure_customer_access(customer_id)
    elif "customers:write" not in actor.permissions and "customers:verify_kyc" not in actor.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for KYC upload.")

    customer = _get_customer_or_404(db, customer_id)
    allowed_types = {"GST_CERT", "IEC_CERT", "PAN_CARD", "AD_CODE_LETTER", "KYC_FORM", "OTHER"}
    if doc_type not in allowed_types:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid KYC doc_type: {doc_type}")

    content = await file.read()
    try:
        stored = StorageService().put_bytes(
            namespace=f"customers/{customer_id}/kyc",
            filename=file.filename or "kyc.pdf",
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    doc = CustomerKycDocument(
        customer_id=customer.id,
        doc_type=doc_type,
        file_name=stored.sanitized_filename,
        object_key=stored.object_key,
        sha256_hash=stored.sha256_hash,
        verification_status="PENDING",
        uploaded_by=actor.user.id,
    )
    db.add(doc)
    if customer.kyc_status == "PENDING":
        customer.kyc_status = "UNDER_REVIEW"

    notify_roles(
        db,
        role_codes=["ACCOUNTS_EXEC", "COMPANY_ADMIN"],
        title=f"KYC Document Uploaded: {customer.legal_name}",
        body=f"{doc_type} uploaded ({doc.file_name}) and awaiting verification.",
        entity_type="customer",
        entity_id=customer.id,
    )
    record_audit_log(
        db,
        action="KYC_DOCUMENT_UPLOADED",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"doc_type": doc_type, "file_name": doc.file_name, "sha256": doc.sha256_hash},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{customer_id}/kyc-documents/{doc_id}/download")
def download_kyc_document(
    customer_id: uuid.UUID,
    doc_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("customers:read")),
    db: Session = Depends(get_db),
):
    actor.ensure_customer_access(customer_id)
    doc = db.scalar(
        select(CustomerKycDocument).where(
            CustomerKycDocument.id == doc_id, CustomerKycDocument.customer_id == customer_id
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KYC document not found.")
    data = StorageService().get_bytes(doc.object_key)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
    )


@router.post("/{customer_id}/kyc-documents/{doc_id}/verify", response_model=CustomerKycDocumentOut)
def verify_kyc_document(
    customer_id: uuid.UUID,
    doc_id: uuid.UUID,
    payload: KycVerificationDecision,
    actor: AuthenticatedActor = Depends(require_permissions("customers:verify_kyc")),
    db: Session = Depends(get_db),
) -> CustomerKycDocument:
    customer = _get_customer_or_404(db, customer_id)
    doc = db.scalar(
        select(CustomerKycDocument).where(
            CustomerKycDocument.id == doc_id, CustomerKycDocument.customer_id == customer_id
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KYC document not found.")

    doc.verification_status = payload.status
    doc.verified_by = actor.user.id
    doc.verified_at = datetime.now(UTC)

    # Update customer's overall KYC status from documents
    all_docs = list(db.scalars(select(CustomerKycDocument).where(CustomerKycDocument.customer_id == customer.id)).all())
    if payload.status == "VERIFIED" and all(d.verification_status == "VERIFIED" for d in all_docs):
        customer.kyc_status = "VERIFIED"
    elif payload.status == "REJECTED":
        customer.kyc_status = "REJECTED"
    else:
        customer.kyc_status = "UNDER_REVIEW"

    notify_customer_users(
        db,
        customer_id=customer.id,
        title=f"KYC Document {payload.status}: {doc.doc_type}",
        body=f"Your KYC status is now {customer.kyc_status}.",
        entity_type="customer",
        entity_id=customer.id,
    )
    record_audit_log(
        db,
        action="KYC_DOCUMENT_VERIFIED",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"doc_id": doc.id, "status": payload.status, "customer_kyc_status": customer.kyc_status},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(doc)
    return doc
