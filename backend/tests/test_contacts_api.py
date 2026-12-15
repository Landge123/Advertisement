
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db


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


@pytest.fixture
def auth_headers(client):
    email = f"contact_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Contact Test User",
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

    token = login_response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def unique_phone():
    number = str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    return "9" + number


def test_create_contact(client, auth_headers, unique_phone):
    response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Rahul Sharma",
            "phone_number": unique_phone,
            "email": "rahul@example.com",
            "custom_fields": {"course": "Data Science"},
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] == "Rahul Sharma"
    assert response.json()["phone_number"] == f"+91{unique_phone}"


def test_duplicate_phone_number(client, auth_headers, unique_phone):
    payload = {
        "full_name": "Rahul Sharma",
        "phone_number": unique_phone,
    }

    first = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json=payload,
    )

    second = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 400


def test_list_contacts(client, auth_headers, unique_phone):
    client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Rahul Sharma",
            "phone_number": unique_phone,
        },
    )

    response = client.get(
        "/api/v1/contacts/",
        headers=auth_headers,
    )

    assert response.status_code == 200

    contacts = response.json()
    expected_phone = f"+91{unique_phone}"

    assert any(
        contact["phone_number"] == expected_phone
        for contact in contacts
    )


def test_search_contacts(client, auth_headers, unique_phone):
    unique_name = f"SearchTest_{uuid.uuid4().hex[:8]}"

    client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": unique_name,
            "phone_number": unique_phone,
        },
    )

    response = client.get(
        f"/api/v1/contacts/?search={unique_name}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["full_name"] == unique_name


def test_update_contact(client, auth_headers, unique_phone):
    create_response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Rahul Sharma",
            "phone_number": unique_phone,
        },
    )

    assert create_response.status_code == 201, create_response.text

    contact_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
        json={"full_name": "Rahul Updated"},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Rahul Updated"


def test_soft_delete_contact(client, auth_headers, unique_phone):
    create_response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Rahul Sharma",
            "phone_number": unique_phone,
        },
    )

    assert create_response.status_code == 201, create_response.text

    contact_id = create_response.json()["id"]

    delete_response = client.delete(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
    )

    assert delete_response.status_code == 204

    get_response = client.get(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
    )

    assert get_response.status_code == 404


def test_contacts_without_authentication(client):
    response = client.get("/api/v1/contacts/")

    assert response.status_code == 401
