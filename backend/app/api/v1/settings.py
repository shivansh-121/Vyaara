"""Company settings, approval requests, and immutable audit log endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.storage import StorageService
from app.models.governance import ApprovalRequest, AuditLog
from app.models.master import Company
from app.models.pricing import Quotation
from app.schemas.settings import (
    ApprovalDecisionIn,
    ApprovalRequestOut,
    AuditLogOut,
    CompanySettingsOut,
    CompanySettingsUpdate,
)

router = APIRouter(tags=["System Settings & Governance"])


@router.get("/settings/company", response_model=CompanySettingsOut)
def get_company_settings(
    _actor: AuthenticatedActor = Depends(require_permissions("settings:read")),
    db: Session = Depends(get_db),
) -> Company:
    company = db.scalars(select(Company)).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company settings record missing.")
    return company


@router.put("/settings/company", response_model=CompanySettingsOut)
def update_company_settings(
    payload: CompanySettingsUpdate,
    actor: AuthenticatedActor = Depends(require_permissions("settings:write")),
    db: Session = Depends(get_db),
) -> Company:
    company = db.scalars(select(Company)).first()
    if company is None:
        company = Company()
        db.add(company)
        db.flush()

    before = {
        "legal_name": company.legal_name,
        "gstin": company.gstin,
        "iec_code": company.iec_code,
        "is_configured": company.is_configured,
    }
    for field, value in payload.model_dump().items():
        setattr(company, field, value)
    company.is_configured = True

    record_audit_log(
        db,
        action="COMPANY_SETTINGS_UPDATED",
        entity_type="company",
        entity_id=company.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state=before,
        after_state={"legal_name": company.legal_name, "gstin": company.gstin, "iec_code": company.iec_code},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(company)
    return company


@router.post("/settings/company/logo", response_model=CompanySettingsOut)
async def upload_company_logo(
    file: UploadFile = File(...),
    actor: AuthenticatedActor = Depends(require_permissions("settings:write")),
    db: Session = Depends(get_db),
) -> Company:
    company = db.scalars(select(Company)).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company settings record missing.")
    content = await file.read()
    try:
        stored = StorageService().put_bytes(
            namespace="company/logo",
            filename=file.filename or "logo.png",
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    company.logo_object_key = stored.object_key
    record_audit_log(
        db,
        action="COMPANY_LOGO_UPDATED",
        entity_type="company",
        entity_id=company.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"logo_object_key": stored.object_key, "sha256": stored.sha256_hash},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(company)
    return company


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    entity_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _actor: AuthenticatedActor = Depends(require_permissions("audit:read")),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    return list(db.scalars(stmt).all())


@router.get("/approvals", response_model=list[ApprovalRequestOut])
def list_approval_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    actor: AuthenticatedActor = Depends(require_permissions("quotations:read")),
    db: Session = Depends(get_db),
) -> list[ApprovalRequest]:
    if actor.is_customer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Internal approval queue is restricted to staff.")
    stmt = select(ApprovalRequest).order_by(desc(ApprovalRequest.created_at))
    if status_filter:
        stmt = stmt.where(ApprovalRequest.status == status_filter)
    return list(db.scalars(stmt).all())


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalRequestOut)
def decide_approval_request(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    actor: AuthenticatedActor = Depends(require_permissions("quotations:approve")),
    db: Session = Depends(get_db),
) -> ApprovalRequest:
    req = db.get(ApprovalRequest, approval_id)
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approval request already decided.")

    if req.required_role not in actor.role_codes and "SUPER_ADMIN" not in actor.role_codes and "COMPANY_ADMIN" not in actor.role_codes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{req.required_role}' is required to decide this request.",
        )

    req.status = payload.decision
    req.decision_by = actor.user.id
    req.decision_notes = payload.notes
    req.decided_at = datetime.now(UTC)

    if req.entity_type == "quotation":
        q = db.get(Quotation, req.entity_id)
        if q is not None and q.offer_status in {"PENDING_APPROVAL", "DRAFT"}:
            if payload.decision == "APPROVED":
                q.offer_status = "APPROVED_INTERNAL"
                q.is_confirmed_offer = q.completeness_status == "COMPLETE_VERIFIED"
            else:
                q.offer_status = "REJECTED"
                q.is_confirmed_offer = False

    record_audit_log(
        db,
        action=f"APPROVAL_{payload.decision}",
        entity_type=req.entity_type,
        entity_id=req.entity_id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"approval_id": req.id, "decision": payload.decision, "notes": payload.notes},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(req)
    return req
