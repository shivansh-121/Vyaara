"""Shared pytest fixtures for unit, integration, security, and financial tests."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

# Configure deterministic test environment before importing application singletons
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "TEST_ONLY_JWT_SECRET_KEY_AT_LEAST_32_BYTES_LONG")
os.environ.setdefault("ALLOW_DEV_SEED", "true")

from app.core.bootstrap import bootstrap_system_data
from app.core.config import get_settings
from app.core.database import Base, build_engine, get_db
from app.core.security import hash_password
from app.main import create_app
from app.models.auth import Role, User, UserRole
from app.models.crm import Customer


@pytest.fixture
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "vyaara_test.db"
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{db_file.as_posix()}"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    os.environ["DATABASE_URL"] = db_url
    os.environ["LOCAL_STORAGE_DIR"] = str(storage_dir)
    os.environ["STORAGE_BACKEND"] = "local"
    get_settings.cache_clear()

    engine = build_engine(db_url)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    session = TestingSessionLocal()
    try:
        bootstrap_system_data(session)
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client


def create_test_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    role_code: str,
    password: str = "StrongPass#2026!",
    customer: Customer | None = None,
) -> User:
    role = db.query(Role).filter(Role.code == role_code).one()
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        is_active=True,
        is_verified=True,
        customer_id=customer.id if customer else None,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    db.refresh(user)
    return user


def auth_headers(client: TestClient, email: str, password: str = "StrongPass#2026!") -> dict[str, str]:
    client.cookies.clear()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
