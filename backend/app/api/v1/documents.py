"""Document templates, structured shipping documents, PDF generation, versioning, and issuance control."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.notifications import notify_customer_users
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.crm import Customer
from app.models.document import Document, DocumentTemplate, DocumentVersion
from app.models.master import Company, Port
from app.models.shipment import Shipment
from app.schemas.document import (
    DocumentCreate,
    DocumentIssueRequest,
    DocumentOut,
    DocumentTemplateOut,
    DocumentVersionCreate,
)
from app.services.pdf_service import generate_shipment_document_pdf

router = APIRouter(prefix="/documents", tags=["Document Management"])


def _validate_against_template(template: DocumentTemplate, shipment: Shipment, structured_data: dict) -> list[str]:
    warnings: list[str] = []
    available = {
        "shipment_reference": shipment.shipment_reference,
        "shipper_name": shipment.shipper_name,
        "consignee_name": shipment.consignee_name,
        "incoterm": shipment.incoterm,
        "vessel_name": shipment.vessel_name,
        "voyage_number": shipment.voyage_number,
        "carrier_booking_ref": shipment.carrier_booking_ref,
        "total_packages": shipment.total_packages,
        "gross_weight_kg": shipment.total_gross_weight_kg,
        "volume_cbm": shipment.total_volume_cbm,
        "container_numbers": [c.container_number for c in shipment.containers],
        "seal_numbers": [c.seal_number for c in shipment.containers if c.seal_number],
        **structured_data,
    }
    for req_field in template.required_fields or []:
        val = available.get(req_field)
        if val is None or val == "" or val == []:
            warnings.append(f"Missing required field '{req_field}' for {template.doc_type}.")
    return warnings


def _load_document(db: Session, doc_id: uuid.UUID) -> Document:
    doc = db.scalar(select(Document).options(selectinload(Document.versions)).where(Document.id == doc_id))
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


@router.get("/templates", response_model=list[DocumentTemplateOut])
def list_document_templates(
    _actor: AuthenticatedActor = Depends(require_permissions("documents:read")),
    db: Session = Depends(get_db),
) -> list[DocumentTemplate]:
    return list(
        db.scalars(select(DocumentTemplate).where(DocumentTemplate.is_active.is_(True)).order_by(DocumentTemplate.doc_type)).all()
    )


@router.get("", response_model=list[DocumentOut])
def list_documents(
    shipment_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permissions("documents:read")),
    db: Session = Depends(get_db),
) -> list[Document]:
    stmt = select(Document).options(selectinload(Document.versions)).order_by(Document.created_at.desc())
    if shipment_id:
        stmt = stmt.where(Document.shipment_id == shipment_id)
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.join(Shipment, Shipment.id == Document.shipment_id).where(
            Shipment.customer_id == actor.user.customer_id,
            Document.customer_visible.is_(True),
        )
    return list(db.scalars(stmt).all())


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document_draft(
    payload: DocumentCreate,
    actor: AuthenticatedActor = Depends(require_permissions("documents:write")),
    db: Session = Depends(get_db),
) -> Document:
    shipment = db.scalar(
        select(Shipment).options(selectinload(Shipment.containers)).where(Shipment.id == payload.shipment_id)
    )
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")

    template = db.scalar(
        select(DocumentTemplate).where(
            DocumentTemplate.doc_type == payload.doc_type, DocumentTemplate.is_active.is_(True)
        )
    )
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No active template for {payload.doc_type}.")

    company = db.scalars(select(Company)).first()
    customer = db.get(Customer, shipment.customer_id)
    pol = db.get(Port, shipment.pol_id)
    pod = db.get(Port, shipment.pod_id)
    if not company or not customer or not pol or not pod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related shipment entities missing.")

    doc = Document(
        shipment_id=shipment.id,
        doc_type=payload.doc_type,
        document_number=payload.document_number,
        issuing_authority=template.issuing_authority,
        responsible_party=template.responsible_role,
        data_source=template.data_source,
        issuance_status="DRAFT",
        signature_required=template.requires_signature,
        customer_visible=payload.customer_visible,
        current_version=1,
        created_by=actor.user.id,
    )
    db.add(doc)
    db.flush()

    warnings = _validate_against_template(template, shipment, payload.structured_data)
    pdf_bytes = generate_shipment_document_pdf(
        document=doc,
        version_no=1,
        structured_data=payload.structured_data,
        shipment=shipment,
        company=company,
        customer=customer,
        pol=pol,
        pod=pod,
        containers=list(shipment.containers),
    )
    stored = StorageService().put_bytes(
        namespace=f"shipments/{shipment.id}/documents",
        filename=f"{payload.doc_type.lower()}_v1.pdf",
        content=pdf_bytes,
    )
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_no=1,
            file_name=stored.sanitized_filename,
            object_key=stored.object_key,
            sha256_hash=stored.sha256_hash,
            structured_data=payload.structured_data,
            validation_warnings=warnings,
            change_reason="Initial draft created",
            created_by=actor.user.id,
        )
    )
    record_audit_log(
        db,
        action="DOCUMENT_DRAFT_CREATED",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"doc_type": doc.doc_type, "version": 1, "warnings": warnings},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_document(db, doc.id)


@router.post("/{document_id}/versions", response_model=DocumentOut)
def create_document_revision(
    document_id: uuid.UUID,
    payload: DocumentVersionCreate,
    actor: AuthenticatedActor = Depends(require_permissions("documents:write")),
    db: Session = Depends(get_db),
) -> Document:
    doc = _load_document(db, document_id)
    if doc.issuance_status == "CANCELLED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot revise a cancelled document.")
    shipment = db.scalar(
        select(Shipment).options(selectinload(Shipment.containers)).where(Shipment.id == doc.shipment_id)
    )
    template = db.scalar(select(DocumentTemplate).where(DocumentTemplate.doc_type == doc.doc_type))
    company = db.scalars(select(Company)).first()
    customer = db.get(Customer, shipment.customer_id) if shipment else None
    pol = db.get(Port, shipment.pol_id) if shipment else None
    pod = db.get(Port, shipment.pod_id) if shipment else None
    if not shipment or not template or not company or not customer or not pol or not pod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related shipment entities missing.")

    previous_status = doc.issuance_status
    doc.current_version += 1
    if payload.document_number:
        doc.document_number = payload.document_number
    # Any revision after approval/issuance requires fresh review & approval before reissuance
    doc.issuance_status = "INTERNAL_REVIEW"
    doc.signed_by_name = None
    doc.signed_at = None

    warnings = _validate_against_template(template, shipment, payload.structured_data)
    pdf_bytes = generate_shipment_document_pdf(
        document=doc,
        version_no=doc.current_version,
        structured_data=payload.structured_data,
        shipment=shipment,
        company=company,
        customer=customer,
        pol=pol,
        pod=pod,
        containers=list(shipment.containers),
    )
    stored = StorageService().put_bytes(
        namespace=f"shipments/{shipment.id}/documents",
        filename=f"{doc.doc_type.lower()}_v{doc.current_version}.pdf",
        content=pdf_bytes,
    )
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_no=doc.current_version,
            file_name=stored.sanitized_filename,
            object_key=stored.object_key,
            sha256_hash=stored.sha256_hash,
            structured_data=payload.structured_data,
            validation_warnings=warnings,
            change_reason=payload.change_reason,
            created_by=actor.user.id,
        )
    )
    record_audit_log(
        db,
        action="DOCUMENT_REVISION_CREATED",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state={"issuance_status": previous_status, "version": doc.current_version - 1},
        after_state={"issuance_status": doc.issuance_status, "version": doc.current_version, "reason": payload.change_reason},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_document(db, doc.id)


@router.post("/{document_id}/upload-official", response_model=DocumentOut)
async def upload_external_official_document(
    document_id: uuid.UUID,
    document_number: str = Form(...),
    change_reason: str = Form(...),
    customer_visible: bool = Form(True),
    file: UploadFile = File(...),
    actor: AuthenticatedActor = Depends(require_permissions("documents:issue")),
    db: Session = Depends(get_db),
) -> Document:
    """Attach an externally issued carrier/government PDF (e.g. MBL, Chamber COO, LEO) as an audited version."""
    doc = _load_document(db, document_id)
    content = await file.read()
    try:
        stored = StorageService().put_bytes(
            namespace=f"shipments/{doc.shipment_id}/documents/official",
            filename=file.filename or "official_document.pdf",
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    doc.current_version += 1
    doc.document_number = document_number.strip()
    doc.issuance_status = "OFFICIALLY_ISSUED"
    doc.customer_visible = customer_visible
    now = datetime.now(UTC)
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_no=doc.current_version,
            file_name=stored.sanitized_filename,
            object_key=stored.object_key,
            sha256_hash=stored.sha256_hash,
            structured_data={"external_upload": True, "document_number": doc.document_number},
            validation_warnings=[],
            change_reason=change_reason,
            approved_by=actor.user.id,
            approved_at=now,
            created_by=actor.user.id,
        )
    )
    if customer_visible:
        shipment_row = db.get(Shipment, doc.shipment_id)
        if shipment_row is not None:
            notify_customer_users(
                db,
                customer_id=shipment_row.customer_id,
                title=f"Official Document Released: {doc.doc_type.replace('_', ' ')}",
                body=f"Ref {doc.document_number} (v{doc.current_version}) is available for download.",
                entity_type="shipment",
                entity_id=doc.shipment_id,
            )
    record_audit_log(
        db,
        action="EXTERNAL_OFFICIAL_DOCUMENT_RECORDED",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"document_number": doc.document_number, "version": doc.current_version, "sha256": stored.sha256_hash},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_document(db, doc.id)


@router.post("/{document_id}/approve", response_model=DocumentOut)
def approve_document_internal(
    document_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("documents:approve")),
    db: Session = Depends(get_db),
) -> Document:
    doc = _load_document(db, document_id)
    if doc.issuance_status in {"CANCELLED", "OFFICIALLY_ISSUED"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Document already in status {doc.issuance_status}.")
    latest = doc.versions[-1]
    if latest.validation_warnings:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "DOCUMENT_VALIDATION_FAILED", "warnings": latest.validation_warnings},
        )
    doc.issuance_status = "APPROVED_INTERNAL"
    latest.approved_by = actor.user.id
    latest.approved_at = datetime.now(UTC)

    record_audit_log(
        db,
        action="DOCUMENT_APPROVED_INTERNAL",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"version": doc.current_version},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_document(db, doc.id)


@router.post("/{document_id}/issue", response_model=DocumentOut)
def issue_document_officially(
    document_id: uuid.UUID,
    payload: DocumentIssueRequest,
    actor: AuthenticatedActor = Depends(require_permissions("documents:issue")),
    db: Session = Depends(get_db),
) -> Document:
    doc = _load_document(db, document_id)
    if doc.issuance_status != "APPROVED_INTERNAL":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document must be APPROVED_INTERNAL before official issuance (current: {doc.issuance_status}).",
        )
    if doc.signature_required and not payload.signed_by_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Authorized signatory name is required to issue this document.",
        )

    shipment = db.scalar(
        select(Shipment).options(selectinload(Shipment.containers)).where(Shipment.id == doc.shipment_id)
    )
    company = db.scalars(select(Company)).first()
    customer = db.get(Customer, shipment.customer_id) if shipment else None
    pol = db.get(Port, shipment.pol_id) if shipment else None
    pod = db.get(Port, shipment.pod_id) if shipment else None
    if not shipment or not company or not customer or not pol or not pod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related shipment entities missing.")

    doc.document_number = payload.document_number.strip()
    doc.issuance_status = "OFFICIALLY_ISSUED"
    doc.signed_by_name = payload.signed_by_name
    doc.signed_at = datetime.now(UTC)
    doc.customer_visible = payload.customer_visible

    # Re-render PDF without draft watermark now that issuance is authorized
    latest = doc.versions[-1]
    pdf_bytes = generate_shipment_document_pdf(
        document=doc,
        version_no=doc.current_version,
        structured_data=latest.structured_data,
        shipment=shipment,
        company=company,
        customer=customer,
        pol=pol,
        pod=pod,
        containers=list(shipment.containers),
    )
    stored = StorageService().put_bytes(
        namespace=f"shipments/{shipment.id}/documents",
        filename=f"{doc.doc_type.lower()}_v{doc.current_version}_issued.pdf",
        content=pdf_bytes,
    )
    latest.file_name = stored.sanitized_filename
    latest.object_key = stored.object_key
    latest.sha256_hash = stored.sha256_hash

    if payload.customer_visible:
        notify_customer_users(
            db,
            customer_id=shipment.customer_id,
            title=f"Document Issued: {doc.doc_type.replace('_', ' ')}",
            body=f"Ref {doc.document_number} for shipment {shipment.shipment_reference} is ready to download.",
            entity_type="shipment",
            entity_id=shipment.id,
        )
    record_audit_log(
        db,
        action="DOCUMENT_OFFICIALLY_ISSUED",
        entity_type="document",
        entity_id=doc.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"document_number": doc.document_number, "signed_by": doc.signed_by_name, "version": doc.current_version},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _load_document(db, doc.id)


@router.get("/{document_id}/versions/{version_no}/download")
def download_document_version(
    document_id: uuid.UUID,
    version_no: int,
    actor: AuthenticatedActor = Depends(require_permissions("documents:read")),
    db: Session = Depends(get_db),
):
    doc = _load_document(db, document_id)
    shipment = db.get(Shipment, doc.shipment_id)
    if shipment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    if actor.is_customer:
        actor.ensure_customer_access(shipment.customer_id)
        if not doc.customer_visible:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Document is internal only.")

    version = next((v for v in doc.versions if v.version_no == version_no), None)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found.")

    content = StorageService().get_bytes(version.object_key)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{version.file_name}"'},
    )
