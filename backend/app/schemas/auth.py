"""Authentication, session, user management, and RBAC Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def _validate_password(value: str) -> str:
    if not any(char.isupper() for char in value):
        raise ValueError("Password must contain an uppercase letter.")
    if not any(char.islower() for char in value):
        raise ValueError("Password must contain a lowercase letter.")
    if not any(char.isdigit() for char in value):
        raise ValueError("Password must contain a digit.")
    if not any(not char.isalnum() for char in value):
        raise ValueError("Password must contain a special character.")
    return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class CustomerRegisterRequest(BaseModel):
    company_legal_name: str = Field(min_length=2, max_length=255)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    password: str = Field(min_length=10, max_length=128)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    gstin: str | None = Field(
        default=None,
        pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$",
    )
    iec_code: str | None = Field(default=None, pattern=r"^[A-Z0-9]{10}$")

    @field_validator("password")
    @classmethod
    def _password_policy(cls, value: str) -> str:
        return _validate_password(value)

    @field_validator("gstin", "iec_code", mode="before")
    @classmethod
    def _normalize_optional_codes(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip().upper()
            return cleaned or None
        return v


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16)


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetRequestOut(BaseModel):
    message: str
    reset_token_preview: str | None = None  # Returned only when ENVIRONMENT in (test, development) and no SMTP


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_policy(cls, value: str) -> str:
        return _validate_password(value)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_at: datetime
    user: "UserOut"


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str | None = None


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None = None
    is_active: bool
    is_verified: bool
    customer_id: uuid.UUID | None = None
    roles: list[str]
    permissions: list[str] = []
    last_login_at: datetime | None = None
    created_at: datetime


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=10, max_length=128)
    role_codes: list[str] = Field(min_length=1)
    customer_id: uuid.UUID | None = None

    @field_validator("password")
    @classmethod
    def _password_policy(cls, value: str) -> str:
        return _validate_password(value)


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None
    role_codes: list[str] | None = None
    customer_id: uuid.UUID | None = None
