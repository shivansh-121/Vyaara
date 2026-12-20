"""Authentication, customer registration, session refresh, logout, and password reset routes."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import get_db
from app.core.outbox import enqueue_outbox
from app.core.rate_limit import enforce_rate_limit
from app.core.rbac import AuthenticatedActor, get_current_actor
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import PasswordResetToken, Permission, Role, RolePermission, User, UserRole, UserSession
from app.models.crm import Customer, CustomerContact
from app.schemas.auth import (
    CustomerRegisterRequest,
    LoginRequest,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    PasswordResetRequestOut,
    RefreshTokenRequest,
    TokenResponse,
    UserOut,
)
from app.schemas.common import MessageResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])

ACCESS_COOKIE = "vyaara_access_token"
REFRESH_COOKIE = "vyaara_refresh_token"
CSRF_COOKIE = "vyaara_csrf_token"


def _set_auth_cookies(response: Response, token_response: TokenResponse, request: Request) -> None:
    settings = get_settings()
    secure = settings.auth_cookie_secure
    same_site = settings.auth_cookie_samesite
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=token_response.access_token,
        httponly=True,
        secure=secure,
        samesite=same_site,
        path="/api/v1",
        max_age=settings.access_token_expire_minutes * 60,
    )
    if token_response.refresh_token:
        response.set_cookie(
            key=REFRESH_COOKIE,
            value=token_response.refresh_token,
            httponly=True,
            secure=secure,
            samesite=same_site,
            path="/api/v1/auth/refresh",
            max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=generate_opaque_token(32),
        httponly=False,
        secure=secure,
        samesite=same_site,
        path="/api/v1",
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


def _hide_refresh_token_for_web(token_response: TokenResponse, request: Request) -> TokenResponse:
    if request.headers.get("x-client-type", "").lower() == "web":
        token_response.refresh_token = None
    return token_response


def _build_user_out(db: Session, user: User) -> UserOut:
    role_codes = list(
        db.scalars(select(Role.code).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)).all()
    )
    perms = list(
        db.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .where(Role.code.in_(role_codes))
        ).all()
    )
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        customer_id=user.customer_id,
        roles=role_codes,
        permissions=sorted(set(perms)),
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _issue_tokens_for_user(db: Session, user: User, request: Request) -> TokenResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    refresh_token = generate_opaque_token(48)
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        user_agent=request.headers.get("user-agent", "")[:500],
        ip_address=request.client.host if request.client else None,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.flush()

    user_out = _build_user_out(db, user)
    access_token, expires_at = create_access_token(
        user_id=user.id,
        session_id=session.id,
        roles=user_out.roles,
        customer_id=user.customer_id,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        user=user_out,
    )


@router.post("/login", response_model=TokenResponse, response_model_exclude_none=True)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = get_settings()
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(key=f"login:ip:{client_ip}", limit=20, window_seconds=60)
    enforce_rate_limit(key=f"login:email:{email}", limit=5, window_seconds=300)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    now = datetime.now(UTC)

    if user is None:
        record_audit_log(
            db,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=email,
            after_state={"reason": "unknown_email"},
            ip_address=client_ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INACTIVE_USER", "message": "Account is deactivated."},
        )

    if user.locked_until is not None:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ACCOUNT_LOCKED", "message": "Account temporarily locked due to failed logins."},
            )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            record_audit_log(
                db,
                action="ACCOUNT_LOCKED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                after_state={"failed_attempts": user.failed_login_attempts},
                ip_address=client_ip,
            )
        else:
            record_audit_log(
                db,
                action="LOGIN_FAILED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                after_state={"failed_attempts": user.failed_login_attempts},
                ip_address=client_ip,
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    token_response = _issue_tokens_for_user(db, user, request)
    record_audit_log(
        db,
        action="LOGIN_SUCCESS",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=token_response.user.roles[0] if token_response.user.roles else None,
        ip_address=client_ip,
    )
    db.commit()
    _set_auth_cookies(response, token_response, request)
    return _hide_refresh_token_for_web(token_response, request)


@router.post(
    "/register-customer",
    response_model=TokenResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def register_customer(
    payload: CustomerRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(key=f"register:ip:{client_ip}", limit=5, window_seconds=3600)
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "An account with this email already exists."},
        )

    customer_role = db.scalar(select(Role).where(Role.code == "CUSTOMER"))
    if customer_role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "SYSTEM_NOT_BOOTSTRAPPED", "message": "CUSTOMER role is not initialized."},
        )

    customer_code = f"CUST-{uuid.uuid4().hex[:8].upper()}"
    customer = Customer(
        customer_code=customer_code,
        legal_name=payload.company_legal_name.strip(),
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        iec_code=payload.iec_code.strip().upper() if payload.iec_code else None,
        city=payload.city,
        state=payload.state,
        country_code=payload.country_code.upper(),
        kyc_status="PENDING",
    )
    db.add(customer)
    db.flush()

    db.add(
        CustomerContact(
            customer_id=customer.id,
            full_name=payload.full_name.strip(),
            email=email,
            phone=payload.phone,
            is_primary=True,
            receives_notifications=True,
        )
    )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=False,
        customer_id=customer.id,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=customer_role.id))
    db.flush()

    token_response = _issue_tokens_for_user(db, user, request)
    record_audit_log(
        db,
        action="CUSTOMER_SELF_REGISTERED",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=user.id,
        actor_role="CUSTOMER",
        after_state={"customer_code": customer_code, "email": email, "kyc_status": "PENDING"},
        ip_address=request.client.host if request.client else None,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "An account with this email already exists."},
        ) from exc
    _set_auth_cookies(response, token_response, request)
    return _hide_refresh_token_for_web(token_response, request)


@router.post("/refresh", response_model=TokenResponse, response_model_exclude_none=True)
def refresh_session(
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(key=f"refresh:ip:{client_ip}", limit=30, window_seconds=60)
    raw_refresh = payload.refresh_token if payload and payload.refresh_token else request.cookies.get(REFRESH_COOKIE)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_REFRESH_TOKEN", "message": "Refresh token is missing."},
        )
    token_hash = hash_token(raw_refresh)
    session = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash).with_for_update()
    )
    now = datetime.now(UTC)
    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_REFRESH_TOKEN", "message": "Refresh token is invalid or revoked."},
        )
    exp = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_EXPIRED", "message": "Refresh session has expired."},
        )

    user = db.scalar(select(User).where(User.id == session.user_id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INACTIVE_USER", "message": "User is inactive."},
        )

    # Rotate refresh token on use
    session.revoked_at = now
    token_response = _issue_tokens_for_user(db, user, request)
    db.commit()
    _set_auth_cookies(response, token_response, request)
    return _hide_refresh_token_for_web(token_response, request)


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> MessageResponse:
    session = db.get(UserSession, actor.session_id)
    if session and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
    record_audit_log(
        db,
        action="LOGOUT",
        entity_type="user_session",
        entity_id=actor.session_id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        ip_address=actor.ip_address,
    )
    db.commit()
    response.delete_cookie(ACCESS_COOKIE, path="/api/v1")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth/refresh")
    response.delete_cookie(CSRF_COOKIE, path="/api/v1")
    return MessageResponse(message="Logged out successfully.")


@router.post("/password-reset/request", response_model=PasswordResetRequestOut)
def request_password_reset(
    payload: PasswordResetRequestIn,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetRequestOut:
    settings = get_settings()
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(key=f"reset-request:ip:{client_ip}", limit=5, window_seconds=3600)
    enforce_rate_limit(key=f"reset-request:email:{email}", limit=3, window_seconds=3600)
    user = db.scalar(select(User).where(User.email == email))
    preview: str | None = None
    if user is not None and user.is_active:
        raw_token = generate_opaque_token(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=settings.password_reset_expire_minutes),
            )
        )
        record_audit_log(
            db,
            action="PASSWORD_RESET_REQUESTED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            ip_address=request.client.host if request.client else None,
        )
        enqueue_outbox(
            db,
            event_type="EMAIL",
            payload={
                "to_email": user.email,
                "subject": "Vyaara ERP Password Reset Instructions",
                "body": (
                    f"Hello {user.full_name},\n\n"
                    f"Use the following password reset token within "
                    f"{settings.password_reset_expire_minutes} minutes:\n{raw_token}\n"
                ),
                "entity_type": "user",
                "entity_id": str(user.id),
            },
            dedupe_key=f"password-reset:{user.id}:{raw_token}",
        )
        db.commit()
        if settings.environment in {"development", "test"}:
            preview = raw_token

    return PasswordResetRequestOut(
        message="If the email exists, password reset instructions have been issued.",
        reset_token_preview=preview,
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    payload: PasswordResetConfirmIn,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(key=f"reset-confirm:ip:{client_ip}", limit=10, window_seconds=3600)
    token_hash = hash_token(payload.token)
    reset_row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash).with_for_update()
    )
    now = datetime.now(UTC)
    if reset_row is None or reset_row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RESET_TOKEN", "message": "Password reset token is invalid or already used."},
        )
    exp = reset_row.expires_at if reset_row.expires_at.tzinfo else reset_row.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EXPIRED_RESET_TOKEN", "message": "Password reset token has expired."},
        )

    user = db.scalar(select(User).where(User.id == reset_row.user_id).with_for_update())
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    reset_row.used_at = now

    # Revoke all active sessions on password reset
    active_sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now

    record_audit_log(
        db,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return MessageResponse(message="Password updated and active sessions revoked.")


@router.get("/me", response_model=UserOut)
def get_me(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> UserOut:
    return _build_user_out(db, actor.user)
