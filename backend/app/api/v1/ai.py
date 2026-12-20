"""AI assistant triage, document cross-check, communication drafting, and mandatory human review routes."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.enquiry import Enquiry, EnquiryAttachment
from app.models.governance import AIExtraction
from app.models.shipment import Shipment
from app.services.ai_service import draft_shipment_update_text, extract_text_from_document_bytes, triage_enquiry_text

router = APIRouter(prefix="/ai", tags=["AI Automation (Human-Reviewed)"])


class AITriageRequest(BaseModel):
    raw_text: str = Field(min_length=5)
    source_entity_type: str = Field(default="enquiry_email")
    source_entity_id: str = Field(default="ad_hoc")


class AIDraftUpdateRequest(BaseModel):
    shipment_id: uuid.UUID


class AIReviewDecision(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED_BY_HUMAN|REJECTED)$")


class AIExtractionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_type: str
    source_entity_type: str
    source_entity_id: str
    model_name: str
    confidence_score: float
    extracted_fields: dict
    missing_fields: list[str]
    warnings: list[str]
    review_status: str
    reviewed_at: datetime | None = None
    created_at: datetime


@router.get("/extractions", response_model=list[AIExtractionOut])
def list_ai_extractions(
    _actor: AuthenticatedActor = Depends(require_permissions("ai:read")),
    db: Session = Depends(get_db),
) -> list[AIExtraction]:
    return list(db.scalars(select(AIExtraction).order_by(desc(AIExtraction.created_at)).limit(100)).all())


@router.post("/triage-enquiry", response_model=AIExtractionOut, status_code=status.HTTP_201_CREATED)
def run_enquiry_triage(
    payload: AITriageRequest,
    actor: AuthenticatedActor = Depends(require_permissions("ai:run")),
    db: Session = Depends(get_db),
) -> AIExtraction:
    res = triage_enquiry_text(payload.raw_text)
    row = AIExtraction(
        task_type="ENQUIRY_TRIAGE",
        source_entity_type=payload.source_entity_type,
        source_entity_id=payload.source_entity_id,
        model_name=res["model_name"],
        confidence_score=res["confidence_score"],
        extracted_fields=res["extracted_fields"],
        missing_fields=res["missing_fields"],
        warnings=res["warnings"],
        review_status="REVIEW_REQUIRED",
    )
    db.add(row)
    db.flush()
    record_audit_log(
        db,
        action="AI_ENQUIRY_TRIAGE_RUN",
        entity_type="ai_extraction",
        entity_id=row.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"confidence": row.confidence_score, "review_status": row.review_status},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/check-enquiry/{enquiry_id}", response_model=AIExtractionOut, status_code=status.HTTP_201_CREATED)
def detect_enquiry_missing_info(
    enquiry_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("ai:run")),
    db: Session = Depends(get_db),
) -> AIExtraction:
    enq = db.get(Enquiry, enquiry_id)
    if enq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found.")
    missing = []
    warnings = []
    if not enq.hs_code:
        missing.append("hs_code")
    if not enq.origin_port_id:
        missing.append("origin_port_id")
    if not enq.destination_port_id:
        missing.append("destination_port_id")
    if not enq.preferred_shipment_date:
        missing.append("preferred_shipment_date")
    if enq.cargo_value is None:
        missing.append("cargo_value")
    if enq.gross_weight_kg == enq.net_weight_kg:
        warnings.append("Gross weight equals net weight; verify tare/packaging weight.")

    row = AIExtraction(
        task_type="MISSING_INFO_DETECTION",
        source_entity_type="enquiry",
        source_entity_id=str(enq.id),
        model_name="deterministic_compliance_checker",
        confidence_score=1,
        extracted_fields={"enquiry_number": enq.enquiry_number},
        missing_fields=missing,
        warnings=warnings,
        review_status="REVIEW_REQUIRED",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/triage-attachment/{enquiry_id}/{attachment_id}", response_model=AIExtractionOut, status_code=status.HTTP_201_CREATED)
def triage_enquiry_attachment(
    enquiry_id: uuid.UUID,
    attachment_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permissions("ai:run")),
    db: Session = Depends(get_db),
) -> AIExtraction:
    enq = db.get(Enquiry, enquiry_id)
    if enq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found.")
    att = db.scalar(
        select(EnquiryAttachment).where(
            EnquiryAttachment.id == attachment_id, EnquiryAttachment.enquiry_id == enquiry_id
        )
    )
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")

    raw_bytes = StorageService().get_bytes(att.object_key)
    extracted_text, doc_warnings = extract_text_from_document_bytes(raw_bytes, att.file_name)
    if extracted_text:
        res = triage_enquiry_text(extracted_text)
        res["warnings"] = [*doc_warnings, *res.get("warnings", [])]
    else:
        res = {
            "model_name": "deterministic_pdf_text_extractor",
            "confidence_score": 0.25,
            "extracted_fields": {"file_name": att.file_name},
            "missing_fields": ["hs_code", "gross_weight_kg", "incoterm"],
            "warnings": doc_warnings,
        }

    row = AIExtraction(
        task_type="DOCUMENT_OCR_EXTRACTION",
        source_entity_type="enquiry_attachment",
        source_entity_id=str(att.id),
        model_name=res["model_name"],
        confidence_score=res["confidence_score"],
        extracted_fields={"enquiry_number": enq.enquiry_number, "file_name": att.file_name, **res["extracted_fields"]},
        missing_fields=res["missing_fields"],
        warnings=res["warnings"],
        review_status="REVIEW_REQUIRED",
    )
    db.add(row)
    db.flush()
    record_audit_log(
        db,
        action="AI_ATTACHMENT_EXTRACTION_RUN",
        entity_type="ai_extraction",
        entity_id=row.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"attachment_id": att.id, "file_name": att.file_name},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/draft-shipment-update", response_model=AIExtractionOut, status_code=status.HTTP_201_CREATED)
def draft_shipment_communication(
    payload: AIDraftUpdateRequest,
    actor: AuthenticatedActor = Depends(require_permissions("ai:run")),
    db: Session = Depends(get_db),
) -> AIExtraction:
    shp = db.get(Shipment, payload.shipment_id)
    if shp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found.")
    res = draft_shipment_update_text(
        shipment_reference=shp.shipment_reference,
        status=shp.status,
        vessel=shp.vessel_name,
        eta=str(shp.eta) if shp.eta else None,
    )
    row = AIExtraction(
        task_type="CUSTOMER_RESPONSE_DRAFT",
        source_entity_type="shipment",
        source_entity_id=str(shp.id),
        model_name=res["model_name"],
        confidence_score=res["confidence_score"],
        extracted_fields=res["extracted_fields"],
        missing_fields=res["missing_fields"],
        warnings=res["warnings"],
        review_status="REVIEW_REQUIRED",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/extractions/{extraction_id}/review", response_model=AIExtractionOut)
def review_ai_extraction(
    extraction_id: uuid.UUID,
    payload: AIReviewDecision,
    actor: AuthenticatedActor = Depends(require_permissions("ai:review")),
    db: Session = Depends(get_db),
) -> AIExtraction:
    row = db.get(AIExtraction, extraction_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI extraction not found.")
    row.review_status = payload.decision
    row.reviewed_by = actor.user.id
    row.reviewed_at = datetime.now(UTC)

    record_audit_log(
        db,
        action=f"AI_EXTRACTION_{payload.decision}",
        entity_type="ai_extraction",
        entity_id=row.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"review_status": row.review_status},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(row)
    return row
