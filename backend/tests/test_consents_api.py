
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
    email = f"consent_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Consent Test User",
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
def consent_resources(client, db_session, auth_headers):
    user_id = uuid.UUID(decode_access_token(auth_headers['Authorization'].removeprefix('Bearer '))['sub'])

    phone = "9" + str(
        uuid.uuid4().int % 1_000_000_000
    ).zfill(9)

    contact_response = client.post(
        "/api/v1/contacts/",
        headers=auth_headers,
        json={
            "full_name": "Consent Test Contact",
            "phone_number": phone,
        },
    )

    assert contact_response.status_code == 201

    channel = Channel(
        user_id=user_id,
        name=f"Consent WhatsApp {uuid.uuid4().hex[:8]}",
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


def consent_payload(resources):
    return {
        **resources,
        "source": "website_form",
        "evidence_reference": "form_submission_001",
        "metadata_json": {"form": "registration"},
    }


def create_test_consent(client, auth_headers, resources):
    response = client.post(
        "/api/v1/consents/",
        headers=auth_headers,
        json=consent_payload(resources),
    )

    assert response.status_code == 201, response.text

    return response.json()


def test_create_consent(client, auth_headers, consent_resources):
    response = client.post(
        "/api/v1/consents/",
        headers=auth_headers,
        json=consent_payload(consent_resources),
    )

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "granted"
    assert response.json()["source"] == "website_form"
    assert response.json()["revoked_at"] is None


def test_list_contact_consents(
    client,
    auth_headers,
    consent_resources,
):
    create_test_consent(client, auth_headers, consent_resources)

    response = client.get(
        f"/api/v1/consents/contact/{consent_resources['contact_id']}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["status"] == "granted"


def test_revoke_consent(
    client,
    auth_headers,
    consent_resources,
):
    create_test_consent(client, auth_headers, consent_resources)

    response = client.post(
        f"/api/v1/consents/contact/{consent_resources['contact_id']}"
        f"/channel/{consent_resources['channel_id']}/revoke",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "revoked"
    assert response.json()["revoked_at"] is not None


def test_duplicate_active_consent(
    client,
    auth_headers,
    consent_resources,
):
    create_test_consent(client, auth_headers, consent_resources)

    response = client.post(
        "/api/v1/consents/",
        headers=auth_headers,
        json=consent_payload(consent_resources),
    )

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


def test_create_consent_for_nonexistent_contact(
    client,
    auth_headers,
    consent_resources,
):
    payload = consent_payload(consent_resources)
    payload["contact_id"] = str(uuid.uuid4())

    response = client.post(
        "/api/v1/consents/",
        headers=auth_headers,
        json=payload,
    )

    assert response.status_code == 400
    assert "contact" in response.json()["detail"].lower()


def test_create_consent_for_inactive_channel(
    client,
    auth_headers,
    consent_resources,
    db_session,
):
    channel = db_session.get(
        Channel,
        uuid.UUID(consent_resources["channel_id"]),
    )

    channel.is_active = False
    db_session.flush()

    response = client.post(
        "/api/v1/consents/",
        headers=auth_headers,
        json=consent_payload(consent_resources),
    )

    assert response.status_code == 400
    assert "inactive" in response.json()["detail"].lower()


def test_consents_without_authentication(client):
    response = client.get(
        f"/api/v1/consents/contact/{uuid.uuid4()}"
    )

    assert response.status_code == 401


def test_revoke_consent_revokes_all_active_grants(
    client,
    auth_headers,
    consent_resources,
    db_session,
):
    from app.models.consent import ConsentRecord

    create_test_consent(
        client,
        auth_headers,
        consent_resources,
    )

    contact_id = uuid.UUID(consent_resources["contact_id"])
    channel_id = uuid.UUID(consent_resources["channel_id"])

    # Simulate legacy duplicate consent data.
    db_session.add(
        ConsentRecord(
            contact_id=contact_id,
            channel_id=channel_id,
            status="granted",
            source="legacy_duplicate_test",
            metadata_json={},
        )
    )

    db_session.flush()

    response = client.post(
        f"/api/v1/consents/contact/{contact_id}"
        f"/channel/{channel_id}/revoke",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    db_session.expire_all()

    records = db_session.query(ConsentRecord).filter_by(
        contact_id=contact_id,
        channel_id=channel_id,
    ).all()

    assert len(records) == 2
    assert all(r.status == "revoked" for r in records)
    assert all(r.revoked_at is not None for r in records)
