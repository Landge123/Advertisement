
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
