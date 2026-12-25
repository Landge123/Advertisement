
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.jwt import decode_access_token
from app.core.database import engine, get_db
from app.models.channel import Channel


@pytest.fixture
def db_session():
    with engine.connect() as connection:
        transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        try:
            yield db
        finally:
            db.close()
            transaction.rollback()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client):
    email = f"suppression_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Suppression Test User",
            "password": password,
        },
    )

    assert register_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login_response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {login_response.json()['access_token']}"
        )
    }


@pytest.fixture
def suppression_resources(client, db_session, auth_headers):
    user_id = uuid.UUID(decode_access_token(auth_headers['Authorization'].removeprefix('Bearer '))['sub'])

    phone = "9" + str(
        uuid.uuid4().int % 1_000_000_000
    ).zfill(9)

    contact_response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Suppression Test Contact",
            "phone_number": phone,
        },
    )

    assert contact_response.status_code == 201

    channel = Channel(
        user_id=user_id,
        name=f"Suppression WhatsApp {uuid.uuid4().hex[:8]}",
        channel_type="messaging",
        provider_name="msg91",
        is_active=True,
        capabilities={},
    )

    db_session.add(channel)
    db_session.flush()

    return {
        "contact_id": contact_response.json()["id"],
        "channel_id": str(channel.id),
    }


def suppression_params(resources):
    return {
        **resources,
        "reason": "User opted out",
        "source": "customer_request",
    }


def add_test_suppression(client, auth_headers, resources):
    response = client.post(
        "/api/v1/suppression/",
        headers=auth_headers,
        params=suppression_params(resources),
    )

    assert response.status_code == 201, response.text
    return response.json()


def test_add_suppression(
    client,
    auth_headers,
    suppression_resources,
):
    response = client.post(
        "/api/v1/suppression/",
        headers=auth_headers,
        params=suppression_params(suppression_resources),
    )

    assert response.status_code == 201, response.text
    assert response.json()["reason"] == "User opted out"
    assert response.json()["source"] == "customer_request"


def test_list_suppressions(
    client,
    auth_headers,
    suppression_resources,
):
    add_test_suppression(
        client,
        auth_headers,
        suppression_resources,
    )

    response = client.get(
        "/api/v1/suppression/",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_filter_suppressions_by_contact(
    client,
    auth_headers,
    suppression_resources,
):
    add_test_suppression(
        client,
        auth_headers,
        suppression_resources,
    )

    response = client.get(
        "/api/v1/suppression/",
        headers=auth_headers,
        params={"contact_id": suppression_resources["contact_id"]},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_check_suppressed_contact(
    client,
    auth_headers,
    suppression_resources,
):
    add_test_suppression(
        client,
        auth_headers,
        suppression_resources,
    )

    response = client.get(
        "/api/v1/suppression/check",
        headers=auth_headers,
        params=suppression_resources,
    )

    assert response.status_code == 200
    assert response.json()["is_suppressed"] is True


def test_check_unsuppressed_contact(
    client,
    auth_headers,
    suppression_resources,
):
    response = client.get(
        "/api/v1/suppression/check",
        headers=auth_headers,
        params=suppression_resources,
    )

    assert response.status_code == 200
    assert response.json()["is_suppressed"] is False


def test_remove_suppression(
    client,
    auth_headers,
    suppression_resources,
):
    add_test_suppression(
        client,
        auth_headers,
        suppression_resources,
    )

    response = client.delete(
        f"/api/v1/suppression/contact/"
        f"{suppression_resources['contact_id']}/channel/"
        f"{suppression_resources['channel_id']}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    check_response = client.get(
        "/api/v1/suppression/check",
        headers=auth_headers,
        params=suppression_resources,
    )

    assert check_response.json()["is_suppressed"] is False


def test_duplicate_suppression_rejected(
    client,
    auth_headers,
    suppression_resources,
):
    add_test_suppression(
        client,
        auth_headers,
        suppression_resources,
    )

    response = client.post(
        "/api/v1/suppression/",
        headers=auth_headers,
        params=suppression_params(suppression_resources),
    )

    assert response.status_code == 400
    assert "already suppressed" in response.json()["detail"].lower()


def test_remove_nonexistent_suppression(
    client,
    auth_headers,
    suppression_resources,
):
    response = client.delete(
        f"/api/v1/suppression/contact/"
        f"{suppression_resources['contact_id']}/channel/"
        f"{suppression_resources['channel_id']}",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_suppression_without_authentication(client):
    response = client.get("/api/v1/suppression/")

    assert response.status_code == 401
