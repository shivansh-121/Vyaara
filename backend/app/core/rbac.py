"""Role-Based Access Control (RBAC) enforcement and authenticated request context."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.auth import Permission, Role, RolePermission, User, UserRole, UserSession

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_DEFINITIONS: dict[str, tuple[str, str]] = {
    "SUPER_ADMIN": ("Super Administrator", "Full system administration, security governance, and audit logs"),
    "COMPANY_ADMIN": ("Company Administrator", "Company configuration, master data, users, and approval overrides"),
    "OPERATIONS_MANAGER": ("Operations Manager", "Booking approvals, shipments, containers, milestones, tracking"),
    "DOCUMENTATION_EXEC": ("Documentation Executive", "Shipping documentation, BL workflows, VGM, COO, templates"),
    "SALES_EXEC": ("Sales Executive", "Customers, enquiries, rate lookup, and commercial quotations"),
    "ACCOUNTS_EXEC": ("Accounts Executive", "Invoices, vendor bills, expenses, payments, credit/debit notes, P&L"),
    "CUSTOMS_COORDINATOR": ("Customs Coordinator", "Export compliance checklists, IEC checks, Shipping Bill, e-SANCHIT"),
    "CUSTOMER": ("Customer", "Customer portal/mobile access restricted strictly to own records"),
}

ALL_PERMISSIONS: list[tuple[str, str, str]] = [
    ("settings:read", "settings", "Read company and system configuration"),
    ("settings:write", "settings", "Update company and system configuration"),
    ("users:read", "users", "View users and roles"),
    ("users:write", "users", "Create, update, and deactivate users and role assignments"),
    ("audit:read", "audit", "Read immutable audit logs"),
    ("customers:read", "crm", "View customers, contacts, and KYC records"),
    ("customers:write", "crm", "Create and edit customer profiles"),
    ("customers:verify_kyc", "crm", "Verify or reject customer KYC documents"),
    ("vendors:read", "vendors", "View vendors"),
    ("vendors:write", "vendors", "Create and edit vendors"),
    ("master:read", "master", "View ports, carriers, currencies, FX rates, HS codes, cargo categories"),
    ("master:write", "master", "Manage ports, carriers, currencies, FX rates, HS codes, cargo categories"),
    ("enquiries:read", "enquiries", "View enquiries and attachments"),
    ("enquiries:write", "enquiries", "Create and update enquiries and upload attachments"),
    ("rates:read", "pricing", "View carrier and vendor rate cards"),
    ("rates:write", "pricing", "Create and update carrier and vendor rate cards"),
    ("quotations:read", "quotations", "View quotations and calculation snapshots"),
    ("quotations:write", "quotations", "Calculate and draft quotations"),
    ("quotations:approve", "quotations", "Approve internal quotations requiring review"),
    ("quotations:accept", "quotations", "Accept or reject commercial quotations"),
    ("bookings:read", "shipments", "View bookings"),
    ("bookings:write", "shipments", "Create and confirm bookings"),
    ("shipments:read", "shipments", "View shipments, containers, and milestones"),
    ("shipments:write", "shipments", "Manage shipments, containers, and verified milestones"),
    ("documents:read", "documents", "View shipment documents and versions"),
    ("documents:write", "documents", "Create document drafts and new versions"),
    ("documents:approve", "documents", "Approve internal documents before issuance"),
    ("documents:issue", "documents", "Mark documents officially issued or superseded"),
    ("customs:read", "customs", "View customs compliance records and checklists"),
    ("customs:write", "customs", "Update customs checklists, CHA assignment, and filing metadata"),
    ("customs:submit", "customs", "Authorize customs filing transitions"),
    ("finance:read", "finance", "View invoices, vendor bills, expenses, payments, and P&L"),
    ("finance:write", "finance", "Draft invoices, record vendor bills, expenses, and payments"),
    ("finance:issue_invoice", "finance", "Approve and officially issue customer invoices"),
    ("finance:adjust", "finance", "Issue credit notes and debit notes"),
    ("reports:read", "reports", "Access management and financial reports"),
    ("ai:read", "ai", "View AI extraction suggestions"),
    ("ai:run", "ai", "Trigger AI triage or extraction jobs"),
    ("ai:review", "ai", "Approve or reject AI extraction outputs"),
]

ROLE_PERMISSION_MAP: dict[str, set[str]] = {
    "SUPER_ADMIN": {code for code, _, _ in ALL_PERMISSIONS},
    "COMPANY_ADMIN": {
        code for code, _, _ in ALL_PERMISSIONS if code not in {"audit:read"}  # or allow audit:read too
    }
    | {"audit:read"},
    "OPERATIONS_MANAGER": {
        "settings:read",
        "customers:read",
        "vendors:read",
        "vendors:write",
        "master:read",
        "master:write",
        "enquiries:read",
        "rates:read",
        "quotations:read",
        "quotations:approve",
        "bookings:read",
        "bookings:write",
        "shipments:read",
        "shipments:write",
        "documents:read",
        "documents:approve",
        "customs:read",
        "finance:read",
        "reports:read",
        "ai:read",
        "ai:run",
        "ai:review",
    },
    "DOCUMENTATION_EXEC": {
        "settings:read",
        "customers:read",
        "master:read",
        "enquiries:read",
        "quotations:read",
        "bookings:read",
        "shipments:read",
        "shipments:write",
        "documents:read",
        "documents:write",
        "documents:approve",
        "documents:issue",
        "customs:read",
        "ai:read",
        "ai:run",
        "ai:review",
    },
    "SALES_EXEC": {
        "settings:read",
        "customers:read",
        "customers:write",
        "vendors:read",
        "master:read",
        "enquiries:read",
        "enquiries:write",
        "rates:read",
        "rates:write",
        "quotations:read",
        "quotations:write",
        "quotations:accept",
        "bookings:read",
        "shipments:read",
        "documents:read",
        "reports:read",
        "ai:read",
        "ai:run",
        "ai:review",
    },
    "ACCOUNTS_EXEC": {
        "settings:read",
        "customers:read",
        "customers:verify_kyc",
        "vendors:read",
        "vendors:write",
        "master:read",
        "master:write",
        "quotations:read",
        "bookings:read",
        "shipments:read",
        "documents:read",
        "finance:read",
        "finance:write",
        "finance:issue_invoice",
        "finance:adjust",
        "reports:read",
    },
    "CUSTOMS_COORDINATOR": {
        "settings:read",
        "customers:read",
        "vendors:read",
        "master:read",
        "enquiries:read",
        "bookings:read",
        "shipments:read",
        "documents:read",
        "documents:write",
        "customs:read",
        "customs:write",
        "customs:submit",
        "ai:read",
        "ai:run",
        "ai:review",
    },
    "CUSTOMER": {
        "master:read",
        "customers:read",
        "enquiries:read",
        "enquiries:write",
        "quotations:read",
        "quotations:accept",
        "shipments:read",
        "documents:read",
        "finance:read",
    },
}


@dataclass
class AuthenticatedActor:
    user: User
    session_id: uuid.UUID
    role_codes: list[str]
    permissions: set[str]
    ip_address: str | None = None

    @property
    def primary_role(self) -> str:
        return self.role_codes[0] if self.role_codes else "UNKNOWN"

    @property
    def is_customer(self) -> bool:
        return "CUSTOMER" in self.role_codes and not any(r != "CUSTOMER" for r in self.role_codes)

    def ensure_customer_access(self, target_customer_id: uuid.UUID) -> None:
        if self.is_customer and self.user.customer_id != target_customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": "Access restricted to your own customer account."},
            )


def get_current_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedActor:
    cookie_token = request.cookies.get("vyaara_access_token")
    raw_token = credentials.credentials if credentials and credentials.credentials else cookie_token
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHENTICATED", "message": "Authentication credentials required."},
        )

    try:
        payload = decode_access_token(raw_token)
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid or expired authentication token."},
        ) from exc

    session = db.get(UserSession, session_id)
    now = datetime.now(UTC)
    if session is None or session.user_id != user_id or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_REVOKED", "message": "Session is invalid or has been revoked."},
        )
    exp = session.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_EXPIRED", "message": "Session has expired."},
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INACTIVE_USER", "message": "User account is inactive."},
        )
    if user.locked_until is not None:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ACCOUNT_LOCKED", "message": "Account is temporarily locked."},
            )

    roles_rows = db.scalars(
        select(Role).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
    ).all()
    role_codes = [r.code for r in roles_rows]

    perm_rows = db.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .where(Role.code.in_(role_codes))
    ).all()

    client_ip = request.client.host if request.client else None
    return AuthenticatedActor(
        user=user,
        session_id=session_id,
        role_codes=role_codes,
        permissions=set(perm_rows),
        ip_address=client_ip,
    )


def require_permissions(*required: str):
    def _dependency(
        request: Request,
        actor: AuthenticatedActor = Depends(get_current_actor),
        db: Session = Depends(get_db),
    ) -> AuthenticatedActor:
        missing = [perm for perm in required if perm not in actor.permissions]
        if missing:
            record_audit_log(
                db,
                action="AUTHORIZATION_DENIED",
                entity_type="endpoint",
                entity_id=request.url.path,
                actor_user_id=actor.user.id,
                actor_role=actor.primary_role,
                after_state={"missing_permissions": missing},
                ip_address=actor.ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "INSUFFICIENT_PERMISSIONS",
                    "message": "You lack required permissions for this operation.",
                    "details": {"missing_permissions": missing},
                },
            )
        return actor

    return _dependency
