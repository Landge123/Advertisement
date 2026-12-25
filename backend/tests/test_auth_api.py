
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db
from datetime import datetime, timedelta, timezone
import jwt

from app.core.config import settings

@pytest.fixture
def client():
    with engine.connect() as connection:
        transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        try:
            with TestClient(app) as test_client:
                yield test_client
        finally:
            app.dependency_overrides.clear()
            db.close()
            transaction.rollback()


def test_register_user(client):
    email = f"test_{uuid.uuid4().hex[:10]}@example.com"

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Test Admin",
            "password": "TestPassword123!",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == email
    assert response.json()["full_name"] == "Test Admin"
    assert "id" in response.json()


def test_duplicate_registration(client):
    email = f"duplicate_{uuid.uuid4().hex[:10]}@example.com"

    payload = {
        "email": email,
        "full_name": "Test Admin",
        "password": "TestPassword123!",
    }

    first_response = client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    second_response = client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_login_success(client):
    email = f"login_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Login Test",
            "password": password,
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert "access_token" in response.json()


def test_login_invalid_password(client):
    email = f"invalid_{uuid.uuid4().hex[:10]}@example.com"

    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Login Test",
            "password": "TestPassword123!",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


def test_current_user_without_token(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_current_user_with_token(client):
    email = f"current_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Current User Test",
            "password": password,
        },
    )

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == email
    assert response.json()["full_name"] == "Current User Test"



def test_current_user_with_expired_token(client):
    now = datetime.now(timezone.utc)

    expired_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401


def test_current_user_with_malformed_subject(client):
    now = datetime.now(timezone.utc)

    malformed_token = jwt.encode(
        {
            "sub": "not-a-valid-uuid",
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {malformed_token}"},
    )

    assert response.status_code == 401


def test_login_rate_limit_blocks_excess_attempts(
    client,
    monkeypatch,
):
    from app.api.v1 import auth

    monkeypatch.setattr(
        auth,
        "get_login_attempts",
        lambda email, ip: (5, 120),
    )

    def should_not_authenticate(*args, **kwargs):
        pytest.fail("Authentication should not run after rate limit")

    monkeypatch.setattr(
        auth,
        "authenticate_user",
        should_not_authenticate,
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "blocked@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"] == (
        "Too many failed login attempts. Try again later."
    )
    assert response.headers["Retry-After"] == "120"


def test_login_failure_records_attempt(
    client,
    monkeypatch,
):
    from app.api.v1 import auth

    recorded = []

    monkeypatch.setattr(
        auth,
        "get_login_attempts",
        lambda email, ip: (0, 0),
    )

    monkeypatch.setattr(
        auth,
        "authenticate_user",
        lambda db, email, password: None,
    )

    monkeypatch.setattr(
        auth,
        "record_login_failure",
        lambda email, ip: recorded.append((email, ip)) or 1,
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "failure@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert len(recorded) == 1
    assert recorded[0][0] == "failure@example.com"


def test_successful_login_clears_rate_limit(
    client,
    monkeypatch,
):
    from app.api.v1 import auth

    cleared = []

    monkeypatch.setattr(
        auth,
        "get_login_attempts",
        lambda email, ip: (2, 300),
    )

    monkeypatch.setattr(
        auth,
        "authenticate_user",
        lambda db, email, password: "test-access-token",
    )

    monkeypatch.setattr(
        auth,
        "clear_login_failures",
        lambda email, ip: cleared.append((email, ip)),
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "success@example.com",
            "password": "CorrectPassword123!",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "test-access-token"
    assert len(cleared) == 1
    assert cleared[0][0] == "success@example.com"
