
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
    email = f"list_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Contact List Test User",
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
def contact_id(client, auth_headers):
    phone = str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    phone = "9" + phone

    response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Test Contact",
            "phone_number": phone,
        },
    )

    assert response.status_code == 201, response.text

    return response.json()["id"]


def create_contact_list(client, auth_headers):
    response = client.post(
        "/api/v1/contact-lists/",
        headers=auth_headers,
        json={
            "name": f"Test List {uuid.uuid4().hex[:8]}",
            "description": "Contact list API test",
        },
    )

    assert response.status_code == 201, response.text

    return response.json()


def test_create_contact_list(client, auth_headers):
    response = client.post(
        "/api/v1/contact-lists/",
        headers=auth_headers,
        json={
            "name": f"Test List {uuid.uuid4().hex[:8]}",
            "description": "Test description",
        },
    )

    assert response.status_code == 201
    assert response.json()["description"] == "Test description"



def test_list_contact_lists(client, auth_headers):
    created_list = create_contact_list(client, auth_headers)

    response = client.get(
        "/api/v1/contact-lists/",
        headers=auth_headers,
    )

    assert response.status_code == 200

    returned_lists = response.json()

    assert isinstance(returned_lists, list)
    assert any(
        item["id"] == created_list["id"]
        for item in returned_lists
    )


def test_get_contact_list(client, auth_headers):
    contact_list = create_contact_list(client, auth_headers)

    response = client.get(
        f"/api/v1/contact-lists/{contact_list['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == contact_list["id"]


def test_contact_list_not_found(client, auth_headers):
    response = client.get(
        f"/api/v1/contact-lists/{uuid.uuid4()}",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_update_contact_list(client, auth_headers):
    contact_list = create_contact_list(client, auth_headers)

    response = client.patch(
        f"/api/v1/contact-lists/{contact_list['id']}",
        headers=auth_headers,
        json={"name": "Updated Contact List"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Contact List"


def test_delete_contact_list(client, auth_headers):
    contact_list = create_contact_list(client, auth_headers)

    response = client.delete(
        f"/api/v1/contact-lists/{contact_list['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    get_response = client.get(
        f"/api/v1/contact-lists/{contact_list['id']}",
        headers=auth_headers,
    )

    assert get_response.status_code == 404


def test_add_contact_to_list(client, auth_headers, contact_id):
    contact_list = create_contact_list(client, auth_headers)

    response = client.post(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
        json={"contact_id": contact_id},
    )

    assert response.status_code == 201, response.text


def test_duplicate_contact_membership(
    client,
    auth_headers,
    contact_id,
):
    contact_list = create_contact_list(client, auth_headers)

    url = (
        f"/api/v1/contact-lists/{contact_list['id']}/contacts"
    )

    payload = {"contact_id": contact_id}

    first = client.post(
        url,
        headers=auth_headers,
        json=payload,
    )

    second = client.post(
        url,
        headers=auth_headers,
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 400


def test_list_contacts_in_contact_list(
    client,
    auth_headers,
    contact_id,
):
    contact_list = create_contact_list(client, auth_headers)

    client.post(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
        json={"contact_id": contact_id},
    )

    response = client.get(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == contact_id


def test_remove_contact_from_list(
    client,
    auth_headers,
    contact_id,
):
    contact_list = create_contact_list(client, auth_headers)

    client.post(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
        json={"contact_id": contact_id},
    )

    response = client.delete(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts/{contact_id}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    list_response = client.get(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
    )

    assert list_response.status_code == 200
    assert list_response.json() == []


def test_add_nonexistent_contact(client, auth_headers):
    contact_list = create_contact_list(client, auth_headers)

    response = client.post(
        f"/api/v1/contact-lists/{contact_list['id']}/contacts",
        headers=auth_headers,
        json={"contact_id": str(uuid.uuid4())},
    )

    assert response.status_code == 400


def test_contact_lists_without_authentication(client):
    response = client.get("/api/v1/contact-lists/")

    assert response.status_code == 401
