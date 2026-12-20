"""Users, roles, and permission administration routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.auth import _build_user_out
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, require_permissions
from app.core.security import hash_password
from app.models.auth import Permission, Role, User, UserRole
from app.schemas.auth import RoleOut, UserCreateRequest, UserOut, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["Users & RBAC"])


def _validate_role_assignment(actor: AuthenticatedActor, role_codes: list[str]) -> None:
    unique_roles = set(role_codes)
    if "CUSTOMER" in unique_roles and len(unique_roles) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_ROLE_COMPOSITION", "message": "CUSTOMER cannot be combined with staff roles."},
        )
    if "SUPER_ADMIN" in unique_roles and "SUPER_ADMIN" not in actor.role_codes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "SUPER_ADMIN_ASSIGNMENT_DENIED", "message": "Only SUPER_ADMIN can assign SUPER_ADMIN."},
        )


@router.get("/roles", response_model=list[RoleOut])
def list_roles(
    _actor: AuthenticatedActor = Depends(require_permissions("users:read")),
    db: Session = Depends(get_db),
) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.code)).all())


@router.get("/permissions")
def list_permissions(
    _actor: AuthenticatedActor = Depends(require_permissions("users:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(select(Permission).order_by(Permission.module, Permission.code)).all()
    return [{"id": str(p.id), "code": p.code, "module": p.module, "description": p.description} for p in rows]


@router.get("", response_model=list[UserOut])
def list_users(
    _actor: AuthenticatedActor = Depends(require_permissions("users:read")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [_build_user_out(db, u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    actor: AuthenticatedActor = Depends(require_permissions("users:write")),
    db: Session = Depends(get_db),
) -> UserOut:
    email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "User email already exists."},
        )

    _validate_role_assignment(actor, payload.role_codes)
    roles = list(db.scalars(select(Role).where(Role.code.in_(payload.role_codes))).all())
    if len(roles) != len(set(payload.role_codes)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_ROLE", "message": "One or more specified role codes do not exist."},
        )
    if any(r.code == "CUSTOMER" for r in roles) and payload.customer_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CUSTOMER_REQUIRED", "message": "CUSTOMER role requires customer_id binding."},
        )
    if not any(r.code == "CUSTOMER" for r in roles) and payload.customer_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CUSTOMER_ID_NOT_ALLOWED", "message": "customer_id is only valid for CUSTOMER role."},
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=True,
        customer_id=payload.customer_id,
    )
    db.add(user)
    db.flush()
    for role in roles:
        db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit_log(
        db,
        action="USER_CREATED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"email": email, "roles": payload.role_codes, "customer_id": payload.customer_id},
        ip_address=actor.ip_address,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "User email already exists."},
        ) from exc
    return _build_user_out(db, user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    actor: AuthenticatedActor = Depends(require_permissions("users:write")),
    db: Session = Depends(get_db),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == actor.user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SELF_DEACTIVATION_DENIED", "message": "You cannot deactivate your own account."},
        )
    if user.id == actor.user.id and payload.role_codes is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SELF_ROLE_CHANGE_DENIED", "message": "You cannot change your own role assignment."},
        )

    before = {"full_name": user.full_name, "is_active": user.is_active, "customer_id": user.customer_id}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.customer_id is not None:
        user.customer_id = payload.customer_id

    if payload.role_codes is not None:
        _validate_role_assignment(actor, payload.role_codes)
        roles = list(db.scalars(select(Role).where(Role.code.in_(payload.role_codes))).all())
        if len(roles) != len(set(payload.role_codes)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role codes provided.")
        if "CUSTOMER" in payload.role_codes and user.customer_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CUSTOMER_REQUIRED", "message": "CUSTOMER role requires customer_id binding."},
            )
        if "CUSTOMER" not in payload.role_codes and payload.customer_id is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CUSTOMER_ID_NOT_ALLOWED", "message": "customer_id is only valid for CUSTOMER role."},
            )
        existing_links = db.scalars(select(UserRole).where(UserRole.user_id == user.id)).all()
        for link in existing_links:
            db.delete(link)
        db.flush()
        for role in roles:
            db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit_log(
        db,
        action="USER_UPDATED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        before_state=before,
        after_state={"full_name": user.full_name, "is_active": user.is_active, "roles": payload.role_codes},
        ip_address=actor.ip_address,
    )
    db.commit()
    return _build_user_out(db, user)
