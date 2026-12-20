"""Application configuration loaded exclusively from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "Vyaara Freight Forwarding ERP"
    api_v1_prefix: str = "/api/v1"

    # Security
    jwt_secret_key: str = Field(
        default="DEV_ONLY_UNSAFE_SECRET_CHANGE_BEFORE_PRODUCTION_32BYTES",
        min_length=32,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    password_reset_expire_minutes: int = 30
    max_failed_login_attempts: int = 5
    lockout_minutes: int = 15

    # CORS
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
    )
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "strict"
    rate_limit_enabled: bool = True

    # Database
    database_url: str = "postgresql+psycopg://vyaara:vyaara_dev_change_me@localhost:5432/vyaara_erp"
    sql_echo: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: Path = Path("./storage")
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket_name: str = "vyaara-documents"
    s3_region: str = "ap-south-1"
    max_upload_size_bytes: int = 25 * 1024 * 1024  # 25 MB

    # Bootstrap & Seed Controls
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None
    bootstrap_admin_name: str | None = None
    allow_dev_seed: bool = False

    # External Integrations (never mock in production)
    ai_provider: Literal["disabled", "openai_compatible"] = "disabled"
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_confidence_threshold: float = 0.85
    icegate_enabled: bool = False
    dgft_enabled: bool = False
    carrier_api_enabled: bool = False

    # Email / SMTP Delivery (never fabricate delivery; defaults safely to disabled)
    smtp_enabled: bool = False
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_use_tls: bool = True

    # Mobile Push Delivery (Firebase Cloud Messaging; defaults safely to disabled)
    fcm_enabled: bool = False
    fcm_server_key: str | None = None
    fcm_endpoint_url: str = "https://fcm.googleapis.com/fcm/send"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, value: object) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                import json

                return list(json.loads(raw))
            return [item.strip() for item in raw.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(v) for v in value]
        return []

    def assert_production_safety(self) -> None:
        if self.environment in {"production", "staging"}:
            if "DEV_ONLY" in self.jwt_secret_key or "CHANGE_ME" in self.jwt_secret_key:
                raise RuntimeError("Insecure JWT_SECRET_KEY configured for production/staging environment.")
            if "CHANGE_ME" in self.database_url or "vyaara_dev_change_me" in self.database_url:
                raise RuntimeError("Default database credentials configured for production/staging environment.")
            if self.storage_backend == "s3" and (
                not self.s3_secret_key or "CHANGE_ME" in self.s3_secret_key or "minio_password" in self.s3_secret_key
            ):
                raise RuntimeError("Insecure S3/MinIO credentials configured for production/staging environment.")
            if self.allow_dev_seed:
                raise RuntimeError("ALLOW_DEV_SEED must be false in production/staging.")
            if "*" in self.cors_origins:
                raise RuntimeError("Wildcard CORS origins are forbidden in production/staging.")
            if any(origin.startswith(("http://localhost", "http://127.")) for origin in self.cors_origins):
                raise RuntimeError("Localhost CORS origins are forbidden in production/staging.")
            if not self.auth_cookie_secure:
                raise RuntimeError("AUTH_COOKIE_SECURE must be true in production/staging.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
