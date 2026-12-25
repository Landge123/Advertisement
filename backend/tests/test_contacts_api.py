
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

def test_list_contacts_includes_inactive_contacts(client, auth_headers, unique_phone):
    created = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={"full_name": "Inactive Listing Test", "phone_number": unique_phone},
    )
    assert created.status_code == 201, created.text

    contact_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
        json={"is_active": False},
    )
    assert updated.status_code == 200, updated.text

    response = client.get("/api/v1/contacts/", headers=auth_headers)
    assert response.status_code == 200, response.text

    matching = [item for item in response.json() if item["id"] == contact_id]
    assert len(matching) == 1
    assert matching[0]["is_active"] is False



def test_contact_cannot_be_accessed_or_modified_by_another_user(
    client,
    auth_headers,
    unique_phone,
):
    # User A creates a contact.
    created = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Workspace Owner Contact",
            "phone_number": unique_phone,
        },
    )
    assert created.status_code == 201, created.text
    contact_id = created.json()["id"]

    # Register and authenticate User B.
    email = f"other_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Other Workspace User",
            "password": password,
        },
    )
    assert registered.status_code == 201, registered.text

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text

    other_headers = {
        "Authorization": f"Bearer {logged_in.json()['access_token']}"
    }

    # User B must not read User A's contact.
    read_response = client.get(
        f"/api/v1/contacts/{contact_id}",
        headers=other_headers,
    )
    assert read_response.status_code == 404

    # User B must not modify User A's contact.
    update_response = client.patch(
        f"/api/v1/contacts/{contact_id}",
        headers=other_headers,
        json={"full_name": "Unauthorized Modification"},
    )
    assert update_response.status_code == 404

    # User B must not delete User A's contact.
    delete_response = client.delete(
        f"/api/v1/contacts/{contact_id}",
        headers=other_headers,
    )
    assert delete_response.status_code == 404

    # User A's original record must remain unchanged.
    owner_read = client.get(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
    )
    assert owner_read.status_code == 200
    assert owner_read.json()["full_name"] == "Workspace Owner Contact"


def test_inactive_contact_can_be_reactivated(client, auth_headers, unique_phone):
    created = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Contact Reactivation Test",
            "phone_number": unique_phone,
        },
    )
    assert created.status_code == 201, created.text
    contact_id = created.json()["id"]

    deactivated = client.patch(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False

    reactivated = client.patch(
        f"/api/v1/contacts/{contact_id}",
        headers=auth_headers,
        json={"is_active": True},
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["is_active"] is True


def test_new_contact_gets_attested_whatsapp_consent(
    client,
    auth_headers,
    unique_phone,
):
    channel_response = client.post(
        "/api/v1/channels/",
        headers=auth_headers,
        json={
            "name": f"Consent WhatsApp {uuid.uuid4().hex[:8]}",
            "channel_type": "messaging",
            "provider_name": "msg91",
            "capabilities": {},
            "is_active": True,
        },
    )
    assert channel_response.status_code == 201, channel_response.text
    channel_id = channel_response.json()["id"]

    provider_response = client.post(
        "/api/v1/provider-accounts/",
        headers=auth_headers,
        json={
            "channel_id": channel_id,
            "provider_key": "mock",
            "display_name": "Consent Test Mock",
            "config": {},
            "is_active": True,
        },
    )
    assert provider_response.status_code == 201, provider_response.text

    contact_response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Attested WhatsApp Contact",
            "phone_number": unique_phone,
        },
    )
    assert contact_response.status_code == 201, contact_response.text

    consent_response = client.get(
        f"/api/v1/consents/contact/{contact_response.json()['id']}",
        headers=auth_headers,
    )
    assert consent_response.status_code == 200, consent_response.text

    records = [
        item for item in consent_response.json()
        if item["channel_id"] == channel_id
    ]
    assert len(records) == 1
    assert records[0]["status"] == "granted"
    assert records[0]["source"] == "user_attested_contact_entry"
    assert records[0]["evidence_reference"] is None
    assert records[0]["metadata_json"]["attestation_type"] == (
        "workspace_user_confirmation"
    )
