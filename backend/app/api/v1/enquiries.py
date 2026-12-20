"""Enquiry creation, retrieval, and attachment management routes."""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.notifications import notify_roles
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.crm import Customer
from app.models.enquiry import Enquiry, EnquiryAttachment
from app.models.master import Company, Port
from app.schemas.enquiry import EnquiryAttachmentOut, EnquiryCreate, EnquiryOut

router = APIRouter(prefix="/enquiries", tags=["Enquiries"])


def _next_enquiry_number(db: Session) -> str:
    company = db.scalars(select(Company).with_for_update()).first()
    if company is None:
        return f"ENQ-{uuid.uuid4().hex[:8].upper()}"
    seq = company.enquiry_next_seq
    company.enquiry_next_seq += 1
    return f"{company.enquiry_prefix}{seq:06d}"


def _get_enquiry_or_404(db: Session, enquiry_id: uuid.UUID) -> Enquiry:
    enq = db.scalar(
        select(Enquiry).options(selectinload(Enquiry.attachments)).where(Enquiry.id == enquiry_id)
    )
    if enq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found.")
    return enq


@router.get("", response_model=list[EnquiryOut])
def list_enquiries(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:read")),
    db: Session = Depends(get_db),
) -> list[Enquiry]:
    stmt = select(Enquiry).options(selectinload(Enquiry.attachments)).order_by(Enquiry.created_at.desc())
    if actor.is_customer:
        if actor.user.customer_id is None:
            return []
        stmt = stmt.where(Enquiry.customer_id == actor.user.customer_id)
    if status_filter:
        stmt = stmt.where(Enquiry.status == status_filter.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Enquiry.enquiry_number.ilike(pattern),
                Enquiry.shipper_name.ilike(pattern),
                Enquiry.consignee_name.ilike(pattern),
                Enquiry.cargo_description.ilike(pattern),
            )
        )
    return list(db.scalars(stmt.offset(offset).limit(limit)).all())


@router.get("/{enquiry_id}", response_model=EnquiryOut)
def get_enquiry(
    enquiry_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:read")),
    db: Session = Depends(get_db),
) -> Enquiry:
    enq = _get_enquiry_or_404(db, enquiry_id)
    actor.ensure_customer_access(enq.customer_id)
    return enq


@router.post("", response_model=EnquiryOut, status_code=status.HTTP_201_CREATED)
def create_enquiry(
    payload: EnquiryCreate,
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:write")),
    db: Session = Depends(get_db),
) -> Enquiry:
    if actor.is_customer:
        if actor.user.customer_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer account missing customer_id.")
        customer_id = actor.user.customer_id
    else:
        if payload.customer_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="customer_id is required.")
        customer_id = payload.customer_id

    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    if payload.origin_port_id and db.get(Port, payload.origin_port_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Origin port not found.")
    if payload.destination_port_id and db.get(Port, payload.destination_port_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Destination port not found.")

    enquiry_number = _next_enquiry_number(db)
    enq = Enquiry(
        enquiry_number=enquiry_number,
        customer_id=customer_id,
        created_by=actor.user.id,
        shipper_name=payload.shipper_name.strip(),
        consignee_name=payload.consignee_name.strip(),
        origin_city=payload.origin_city.strip(),
        origin_port_id=payload.origin_port_id,
        destination_city=payload.destination_city.strip(),
        destination_port_id=payload.destination_port_id,
        transport_mode=payload.transport_mode,
        operation_type=payload.operation_type,
        shipment_type=payload.shipment_type,
        cargo_category_id=payload.cargo_category_id,
        cargo_description=payload.cargo_description.strip(),
        hs_code=payload.hs_code,
        package_count=payload.package_count,
        gross_weight_kg=payload.gross_weight_kg,
        net_weight_kg=payload.net_weight_kg,
        dimensions_note=payload.dimensions_note,
        volume_cbm=payload.volume_cbm,
        container_type=payload.container_type,
        container_count=payload.container_count,
        cargo_value=payload.cargo_value,
        cargo_value_currency=payload.cargo_value_currency.upper() if payload.cargo_value_currency else None,
        incoterm=payload.incoterm,
        is_dangerous_goods=payload.is_dangerous_goods,
        dg_un_number=payload.dg_un_number,
        dg_class=payload.dg_class,
        preferred_shipment_date=payload.preferred_shipment_date,
        status="SUBMITTED",
        notes=payload.notes,
        is_test_data=payload.is_test_data,
    )
    db.add(enq)
    db.flush()

    notify_roles(
        db,
        role_codes=["SALES_EXEC", "OPERATIONS_MANAGER"],
        title=f"New Freight Enquiry: {enquiry_number}",
        body=f"{enq.origin_city} -> {enq.destination_city} ({enq.shipment_type} / {enq.incoterm})",
        entity_type="enquiry",
        entity_id=enq.id,
    )
    record_audit_log(
        db,
        action="ENQUIRY_CREATED",
        entity_type="enquiry",
        entity_id=enq.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={
            "enquiry_number": enquiry_number,
            "customer_id": customer_id,
            "incoterm": enq.incoterm,
            "shipment_type": enq.shipment_type,
        },
        ip_address=actor.ip_address,
    )
    db.commit()
    return _get_enquiry_or_404(db, enq.id)


@router.post("/{enquiry_id}/attachments", response_model=EnquiryAttachmentOut, status_code=status.HTTP_201_CREATED)
async def upload_enquiry_attachment(
    enquiry_id: uuid.UUID,
    attachment_type: str = Form(...),
    file: UploadFile = File(...),
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:write")),
    db: Session = Depends(get_db),
) -> EnquiryAttachment:
    enq = _get_enquiry_or_404(db, enquiry_id)
    actor.ensure_customer_access(enq.customer_id)

    allowed = {"COMMERCIAL_INVOICE", "PACKING_LIST", "MSDS", "OTHER"}
    if attachment_type not in allowed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid attachment_type: {attachment_type}")

    content = await file.read()
    try:
        stored = StorageService().put_bytes(
            namespace=f"enquiries/{enquiry_id}",
            filename=file.filename or "attachment.pdf",
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    att = EnquiryAttachment(
        enquiry_id=enq.id,
        attachment_type=attachment_type,
        file_name=stored.sanitized_filename,
        mime_type=file.content_type or "application/octet-stream",
        file_size_bytes=stored.size_bytes,
        object_key=stored.object_key,
        sha256_hash=stored.sha256_hash,
        uploaded_by=actor.user.id,
    )
    db.add(att)
    record_audit_log(
        db,
        action="ENQUIRY_ATTACHMENT_UPLOADED",
        entity_type="enquiry",
        entity_id=enq.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"attachment_type": attachment_type, "file_name": att.file_name, "sha256": att.sha256_hash},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(att)
    return att


@router.get("/{enquiry_id}/attachments/{attachment_id}/download")
def download_enquiry_attachment(
    enquiry_id: uuid.UUID,
    attachment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("enquiries:read")),
    db: Session = Depends(get_db),
):
    enq = _get_enquiry_or_404(db, enquiry_id)
    actor.ensure_customer_access(enq.customer_id)
    att = db.scalar(
        select(EnquiryAttachment).where(
            EnquiryAttachment.id == attachment_id, EnquiryAttachment.enquiry_id == enquiry_id
        )
    )
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    data = StorageService().get_bytes(att.object_key)
    return Response(
        content=data,
        media_type=att.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{att.file_name}"'},
    )
