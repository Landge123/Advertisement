
import uuid
from uuid import UUID
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.jwt import decode_access_token
from app.core.config import settings
from app.core.credential_encryption import encrypt_provider_credentials
from app.core.database import engine, get_db
from app.models.channel import Channel
from app.models.contact_list import ContactList
from app.models.provider_account import ProviderAccount

from app.models.contact import Contact
from app.models.contact_list_member import ContactListMember
from app.models.consent import ConsentRecord
from app.models.suppression import Suppression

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
    email = f"campaign_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Campaign Test User",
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
def campaign_resources(db_session, auth_headers, monkeypatch):
    test_key = Fernet.generate_key().decode('ascii')
    monkeypatch.setattr(settings, 'MSG91_CREDENTIALS_ENCRYPTION_KEY', test_key)
    user_id = uuid.UUID(decode_access_token(auth_headers['Authorization'].removeprefix('Bearer '))['sub'])

    contact_list = ContactList(
        user_id=user_id,
        name=f"Campaign List {uuid.uuid4().hex[:8]}",
        description="Campaign API test list",
    )

    channel = Channel(
        user_id=user_id,
        name=f"WhatsApp {uuid.uuid4().hex[:8]}",
        channel_type="messaging",
        provider_name="msg91",
        is_active=True,
        capabilities={},
    )

    db_session.add_all([contact_list, channel])
    db_session.flush()

    provider_account = ProviderAccount(
        user_id=user_id,
        channel_id=channel.id,
        provider_key="msg91",
        display_name="Test MSG91 Account",
        config=encrypt_provider_credentials({
            "authkey": "test-msg91-auth-key",
            "integrated_number": "919876543210",
        }),
        is_active=True,
    )

    db_session.add(provider_account)
    db_session.flush()

    return {
        "contact_list_id": str(contact_list.id),
        "channel_id": str(channel.id),
        "provider_account_id": str(provider_account.id),
    }


def campaign_payload(resources):
    return {
        "name": "Test Campaign",
        "description": "Campaign API test",
        **resources,
        "template_name": "hello_world",
        "template_language": "en",
        "template_components": {},
    }


def create_test_campaign(client, auth_headers, resources):
    response = client.post(
        "/api/v1/campaigns/",
        headers=auth_headers,
        json=campaign_payload(resources),
    )

    assert response.status_code == 201, response.text

    return response.json()


def test_create_campaign(client, auth_headers, campaign_resources):
    response = client.post(
        "/api/v1/campaigns/",
        headers=auth_headers,
        json=campaign_payload(campaign_resources),
    )

    assert response.status_code == 201, response.text
    assert response.json()["name"] == "Test Campaign"
    assert response.json()["status"] == "draft"


def test_list_campaigns(client, auth_headers, campaign_resources):
    create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    response = client.get(
        "/api/v1/campaigns/",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_campaign(client, auth_headers, campaign_resources):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == campaign["id"]


def test_campaign_not_found(client, auth_headers):
    response = client.get(
        f"/api/v1/campaigns/{uuid.uuid4()}",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_campaign_without_authentication(client):
    response = client.get("/api/v1/campaigns/")

    assert response.status_code == 401


def test_schedule_campaign(client, auth_headers, campaign_resources):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    scheduled_at = (
        datetime.now(timezone.utc) + timedelta(days=1)
    ).isoformat()

    response = client.patch(
        f"/api/v1/campaigns/{campaign['id']}/schedule",
        headers=auth_headers,
        json={"scheduled_at": scheduled_at},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "scheduled"
    assert response.json()["scheduled_at"] is not None


def test_schedule_campaign_with_past_time(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    scheduled_at = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).isoformat()

    response = client.patch(
        f"/api/v1/campaigns/{campaign['id']}/schedule",
        headers=auth_headers,
        json={"scheduled_at": scheduled_at},
    )

    assert response.status_code == 400
    assert "future" in response.json()["detail"]


def test_schedule_campaign_without_timezone(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    scheduled_at = (
        datetime.now(timezone.utc) + timedelta(days=1)
    ).replace(tzinfo=None).isoformat()

    response = client.patch(
        f"/api/v1/campaigns/{campaign['id']}/schedule",
        headers=auth_headers,
        json={"scheduled_at": scheduled_at},
    )

    assert response.status_code == 400
    assert "timezone" in response.json()["detail"]


def test_schedule_already_scheduled_campaign(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    scheduled_at = (
        datetime.now(timezone.utc) + timedelta(days=1)
    ).isoformat()

    first_response = client.patch(
        f"/api/v1/campaigns/{campaign['id']}/schedule",
        headers=auth_headers,
        json={"scheduled_at": scheduled_at},
    )

    assert first_response.status_code == 200

    second_response = client.patch(
        f"/api/v1/campaigns/{campaign['id']}/schedule",
        headers=auth_headers,
        json={"scheduled_at": scheduled_at},
    )

    assert second_response.status_code == 400
    assert "Only draft campaigns" in second_response.json()["detail"]


@pytest.fixture
def recipient_resources(
    client,
    db_session,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    # Generate a unique valid Indian mobile number.
    phone_number = f"9{uuid.uuid4().int % 10**9:09d}"

    contact_response = client.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Eligibility Test Contact",
            "phone_number": phone_number,
        },
        headers=auth_headers,
    )

    assert contact_response.status_code == 201, contact_response.text

    contact_id = uuid.UUID(contact_response.json()["id"])

    # Add contact to the campaign's contact list.
    membership = ContactListMember(
        contact_id=contact_id,
        contact_list_id=uuid.UUID(
            campaign_resources["contact_list_id"]
        ),
    )

    # Reuse consent created by the contact API.
    consent = db_session.scalar(
        select(ConsentRecord).where(
            ConsentRecord.contact_id == contact_id,
            ConsentRecord.channel_id == uuid.UUID(
                campaign_resources["channel_id"]
            ),
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
    )

    assert consent is not None

    db_session.add(membership)
    db_session.flush()

    return {
        "campaign": campaign,
        "contact_id": contact_id,
        "phone_number": phone_number,
    }


def test_dispatch_campaign_now_queues_eligible_draft(
    client,
    auth_headers,
    recipient_resources,
    monkeypatch,
):
    queued = []
    monkeypatch.setattr(
        "app.api.v1.campaigns.send_campaign.delay",
        lambda campaign_id: queued.append(campaign_id),
    )

    campaign_id = recipient_resources["campaign"]["id"]
    response = client.post(
        f"/api/v1/campaigns/{campaign_id}/dispatch-now",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "running"
    assert data["eligible_count"] == 1
    assert queued == [campaign_id]


def test_dispatch_campaign_now_rejects_zero_eligible_recipients(
    client,
    auth_headers,
    campaign_resources,
    monkeypatch,
):
    queued = []
    monkeypatch.setattr(
        "app.api.v1.campaigns.send_campaign.delay",
        lambda campaign_id: queued.append(campaign_id),
    )

    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    response = client.post(
        f"/api/v1/campaigns/{campaign['id']}/dispatch-now",
        headers=auth_headers,
    )

    assert response.status_code == 400
    assert "no eligible recipients" in response.json()["detail"].lower()
    assert queued == []


def test_preview_campaign_recipients_marks_valid_contact_eligible(
    client,
    auth_headers,
    recipient_resources,
):
    campaign_id = recipient_resources["campaign"]["id"]

    response = client.get(
        f"/api/v1/campaigns/{campaign_id}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 1
    assert data["excluded_count"] == 0

    assert len(data["eligible"]) == 1

    eligible_contact = data["eligible"][0]

    assert eligible_contact["contact_id"] == str(
        recipient_resources["contact_id"]
    )

    assert eligible_contact["phone_number"] == (
        "+91" + recipient_resources["phone_number"]
    )

    assert data["excluded"] == []

def test_preview_excludes_contact_without_consent(
    client,
    auth_headers,
    db_session,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    phone_number = f"9{uuid.uuid4().int % 10**9:09d}"

    contact_response = client.post(
        "/api/v1/contacts/",
        json={
            "full_name": "No Consent Contact",
            "phone_number": phone_number,
        },
        headers=auth_headers,
    )

    assert contact_response.status_code == 201, contact_response.text

    contact_id = uuid.UUID(contact_response.json()["id"])

    # Remove automatic consent only inside this test transaction.
    db_session.query(ConsentRecord).filter_by(
        contact_id=contact_id,
        channel_id=uuid.UUID(
            campaign_resources["channel_id"]
        ),
    ).delete(synchronize_session=False)

    db_session.flush()


    db_session.add(
        ContactListMember(
            contact_id=contact_id,
            contact_list_id=uuid.UUID(
                campaign_resources["contact_list_id"]
            ),
        )
    )
    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1

    assert "missing_or_revoked_consent" in (
        data["excluded"][0]["reasons"]
    )


def test_preview_excludes_suppressed_contact(
    client,
    auth_headers,
    db_session,
    recipient_resources,
    campaign_resources,
):
    campaign = recipient_resources["campaign"]
    contact_id = recipient_resources["contact_id"]

    db_session.add(
        Suppression(
            contact_id=contact_id,
            channel_id=uuid.UUID(
                campaign_resources["channel_id"]
            ),
            reason="User opted out",
            source="test",
        )
    )
    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1
    assert "suppressed" in data["excluded"][0]["reasons"]


def test_preview_excludes_contact_with_revoked_consent(
    client,
    auth_headers,
    db_session,
    recipient_resources,
):
    campaign = recipient_resources["campaign"]
    contact_id = recipient_resources["contact_id"]

    consent = db_session.query(ConsentRecord).filter_by(
        contact_id=contact_id,
        channel_id=uuid.UUID(
            recipient_resources["campaign"]["channel_id"]
        ),
    ).first()

    assert consent is not None

    consent.status = "revoked"
    consent.revoked_at = datetime.now(timezone.utc)

    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1
    assert "missing_or_revoked_consent" in (
        data["excluded"][0]["reasons"]
    )

def test_preview_excludes_inactive_contact(
    client,
    auth_headers,
    db_session,
    recipient_resources,
):
    campaign = recipient_resources["campaign"]
    contact_id = recipient_resources["contact_id"]

    contact = db_session.get(Contact, contact_id)

    assert contact is not None

    contact.is_active = False
    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1
    assert "inactive_contact" in data["excluded"][0]["reasons"]

def test_preview_excludes_contact_with_invalid_phone_number(
    client,
    auth_headers,
    db_session,
    recipient_resources,
):
    campaign = recipient_resources["campaign"]
    contact_id = recipient_resources["contact_id"]

    contact = db_session.get(Contact, contact_id)

    assert contact is not None

    # Set an invalid phone number.
    contact.phone_number = "invalid-phone"
    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1

    assert "invalid_phone_number" in (
        data["excluded"][0]["reasons"]
    )

    assert data["eligible"] == []

def test_preview_ignores_contact_outside_campaign_list(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    phone_number = f"9{uuid.uuid4().int % 10**9:09d}"

    contact_response = client.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Outside List Contact",
            "phone_number": phone_number,
        },
        headers=auth_headers,
    )

    assert contact_response.status_code == 201, contact_response.text

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 0
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 0
    assert data["eligible"] == []
    assert data["excluded"] == []

def test_preview_campaign_recipients_not_found(
    client,
    auth_headers,
):
    response = client.get(
        f"/api/v1/campaigns/{uuid.uuid4()}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Campaign not found"

def test_preview_campaign_recipients_without_authentication(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview"
    )

    assert response.status_code == 401


def test_preview_returns_all_exclusion_reasons_for_contact(
    client,
    auth_headers,
    db_session,
    recipient_resources,
    campaign_resources,
):
    campaign = recipient_resources["campaign"]
    contact_id = recipient_resources["contact_id"]

    contact = db_session.get(Contact, contact_id)
    assert contact is not None

    # Make the contact inactive and give it an invalid phone.
    contact.is_active = False
    contact.phone_number = "invalid-phone"

    # Revoke the existing consent.
    consent = db_session.query(ConsentRecord).filter_by(
        contact_id=contact_id,
        channel_id=uuid.UUID(campaign_resources["channel_id"]),
    ).first()

    assert consent is not None

    consent.status = "revoked"
    consent.revoked_at = datetime.now(timezone.utc)

    # Also suppress the contact.
    db_session.add(
        Suppression(
            contact_id=contact_id,
            channel_id=uuid.UUID(
                campaign_resources["channel_id"]
            ),
            reason="Test suppression",
            source="test",
        )
    )

    db_session.flush()

    response = client.get(
        f"/api/v1/campaigns/{campaign['id']}/recipients/preview",
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_contacts"] == 1
    assert data["eligible_count"] == 0
    assert data["excluded_count"] == 1

    reasons = data["excluded"][0]["reasons"]

    assert "inactive_contact" in reasons
    assert "invalid_phone_number" in reasons
    assert "missing_or_revoked_consent" in reasons
    assert "suppressed" in reasons

    assert data["eligible"] == []



# ============================================================
# DELIVERY ENGINE TESTS
# ============================================================

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models.campaign import Campaign
from app.models.delivery import Delivery
from app.modules.campaigns import delivery_service
from app.integrations.messaging.whatsapp.msg91.exceptions import (
    MSG91APIError,
    MSG91ConnectionError,
)


@pytest.fixture
def delivery_session_binding(db_session, monkeypatch):
    """
    Bind delivery-service sessions to the existing test transaction.
    This prevents delivery tests from committing permanent test data.
    """
    test_session_factory = sessionmaker(
        bind=db_session.connection(),
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    monkeypatch.setattr(
        delivery_service,
        "SessionLocal",
        test_session_factory,
    )

    return test_session_factory


def activate_campaign(db_session, campaign_id):
    campaign = db_session.get(Campaign, uuid.UUID(str(campaign_id)))

    assert campaign is not None

    campaign.status = "running"
    db_session.flush()

    return campaign


def get_delivery(db_session, campaign_id, contact_id):
    return db_session.scalar(
        select(Delivery).where(
            Delivery.campaign_id == uuid.UUID(str(campaign_id)),
            Delivery.contact_id == uuid.UUID(str(contact_id)),
        )
    )


class SuccessfulMSG91Client:
    def __init__(self, config=None):
        self.config = config

    async def send_template(self, request):
        return {
            "status": "success",
            "request_id": "test-message-123",
        }


class RejectedMSG91Client:
    def __init__(self, config=None):
        self.config = config

    async def send_template(self, request):
        raise MSG91APIError("MSG91 rejected the request.")


class TimeoutMSG91Client:
    def __init__(self, config=None):
        self.config = config

    async def send_template(self, request):
        raise MSG91ConnectionError("MSG91 request timed out.")


def test_prepare_campaign_deliveries_creates_pending_delivery(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    created = delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    assert created == 1
    assert delivery is not None
    assert delivery.status == "pending"
    assert delivery.attempt_count == 0


def test_prepare_campaign_deliveries_prevents_duplicates(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    first_count = delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    second_count = delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    deliveries = db_session.scalars(
        select(Delivery).where(
            Delivery.campaign_id == campaign.id
        )
    ).all()

    assert first_count == 1
    assert second_count == 0
    assert len(deliveries) == 1


def test_process_delivery_success(
    db_session,
    recipient_resources,
    delivery_session_binding,
    monkeypatch,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    monkeypatch.setattr(
        delivery_service,
        "MSG91Client",
        SuccessfulMSG91Client,
    )

    result = delivery_service.process_delivery(delivery.id)

    db_session.expire_all()

    delivery = db_session.get(Delivery, delivery.id)

    assert result == "sent"
    assert delivery.status == "sent"
    assert delivery.attempt_count == 1
    assert delivery.provider_message_id == "test-message-123"
    assert delivery.sent_at is not None


def test_process_delivery_provider_rejection(
    db_session,
    recipient_resources,
    delivery_session_binding,
    monkeypatch,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    monkeypatch.setattr(
        delivery_service,
        "MSG91Client",
        RejectedMSG91Client,
    )

    result = delivery_service.process_delivery(delivery.id)

    db_session.expire_all()
    delivery = db_session.get(Delivery, delivery.id)

    assert result == "failed"
    assert delivery.status == "failed"
    assert delivery.attempt_count == 1
    assert "rejected" in delivery.error_message.lower()


def test_process_delivery_timeout_marks_unknown(
    db_session,
    recipient_resources,
    delivery_session_binding,
    monkeypatch,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    monkeypatch.setattr(
        delivery_service,
        "MSG91Client",
        TimeoutMSG91Client,
    )

    result = delivery_service.process_delivery(delivery.id)

    db_session.expire_all()
    delivery = db_session.get(Delivery, delivery.id)

    assert result == "unknown"
    assert delivery.status == "unknown"
    assert delivery.attempt_count == 1
    assert "uncertain" in delivery.error_message.lower()


def test_process_delivery_skips_revoked_consent(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    consent = db_session.scalar(
        select(ConsentRecord).where(
            ConsentRecord.contact_id == campaign_data["contact_id"],
            ConsentRecord.channel_id == campaign.channel_id,
        )
    )

    assert consent is not None

    consent.revoked_at = datetime.now(timezone.utc)
    db_session.flush()

    result = delivery_service.process_delivery(delivery.id)

    db_session.expire_all()
    delivery = db_session.get(Delivery, delivery.id)

    assert result == "skipped"
    assert delivery.status == "skipped"
    assert delivery.attempt_count == 1


def test_process_delivery_does_not_claim_already_processed_delivery(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    delivery.status = "sent"
    delivery.attempt_count = 1
    db_session.flush()

    result = delivery_service.process_delivery(delivery.id)

    assert result == "not_claimed"

    db_session.expire_all()
    delivery = db_session.get(Delivery, delivery.id)

    assert delivery.status == "sent"
    assert delivery.attempt_count == 1


def test_finalize_campaign_completes_successful_campaign(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    delivery.status = "sent"
    db_session.flush()

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "completed"
    assert campaign.status == "completed"


def test_finalize_campaign_fails_when_delivery_is_unknown(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        campaign_data["contact_id"],
    )

    delivery.status = "unknown"
    db_session.flush()

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "failed"
    assert campaign.status == "failed"


def test_finalize_campaign_remains_running_with_pending_deliveries(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign_data = recipient_resources
    campaign = activate_campaign(
        db_session,
        campaign_data["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "running"
    assert campaign.status == "running"


def test_stale_processing_delivery_becomes_unknown(
    db_session,
    recipient_resources,
    delivery_session_binding,
    monkeypatch,
):
    from datetime import timedelta

    from app.core.config import settings

    campaign_id = UUID(recipient_resources["campaign"]["id"])

    campaign = db_session.get(Campaign, campaign_id)
    campaign.status = "running"
    db_session.commit()

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign_id,
        recipient_resources["contact_id"],
    )

    delivery.status = "processing"
    delivery.updated_at = (
        datetime.now(timezone.utc) - timedelta(hours=1)
    )
    db_session.commit()

    monkeypatch.setattr(
        settings,
        "DELIVERY_PROCESSING_TIMEOUT_MINUTES",
        30,
    )

    result = delivery_service.recover_stale_deliveries()

    db_session.refresh(delivery)
    db_session.refresh(campaign)

    assert result["recovered_count"] == 1
    assert delivery.status == "unknown"
    assert campaign.status == "failed"

    # A late worker result must not overwrite the recovered outcome.
    delivery_service._set_delivery_result(
        delivery.id,
        "sent",
        response={"status": "success"},
    )

    db_session.refresh(delivery)
    assert delivery.status == "unknown"


def test_campaign_cannot_be_accessed_or_modified_by_another_user(
    client,
    auth_headers,
    campaign_resources,
):
    # User A creates a campaign.
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )
    campaign_id = campaign["id"]

    # Register and authenticate User B.
    email = f"other_campaign_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Other Campaign Workspace User",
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

    # User B must not see User A's campaign in their collection.
    list_response = client.get(
        "/api/v1/campaigns/",
        headers=other_headers,
    )
    assert list_response.status_code == 200, list_response.text
    assert all(item["id"] != campaign_id for item in list_response.json())

    # User B must not read the campaign.
    assert client.get(
        f"/api/v1/campaigns/{campaign_id}",
        headers=other_headers,
    ).status_code == 404

    # User B must not change its status.
    assert client.patch(
        f"/api/v1/campaigns/{campaign_id}/status",
        headers=other_headers,
        json={"status": "cancelled"},
    ).status_code == 404

    # User B must not change its schedule.
    scheduled_at = (
        datetime.now(timezone.utc) + timedelta(days=1)
    ).isoformat()

    assert client.patch(
        f"/api/v1/campaigns/{campaign_id}/schedule",
        headers=other_headers,
        json={
            "scheduled_at": scheduled_at,
            "timezone": "Asia/Kolkata",
        },
    ).status_code == 404

    # User B must not preview another user's recipients.
    assert client.get(
        f"/api/v1/campaigns/{campaign_id}/recipients/preview",
        headers=other_headers,
    ).status_code == 404

    # User B must not dispatch another user's campaign.
    assert client.post(
        f"/api/v1/campaigns/{campaign_id}/dispatch",
        headers=other_headers,
    ).status_code == 404

    # Verify the owner can still read the unchanged campaign.
    owner_read = client.get(
        f"/api/v1/campaigns/{campaign_id}",
        headers=auth_headers,
    )
    assert owner_read.status_code == 200
    assert owner_read.json()["id"] == campaign_id
    assert owner_read.json()["status"] == "draft"


def test_campaign_creation_rejects_each_foreign_resource(
    client,
    db_session,
    auth_headers,
    campaign_resources,
):
    # Create User B.
    email = f"foreign_resources_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Foreign Resource Test User",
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

    other_user_id = uuid.UUID(
        decode_access_token(
            other_headers["Authorization"].removeprefix("Bearer ")
        )["sub"]
    )

    # Create User B's own resources.
    own_list = ContactList(
        user_id=other_user_id,
        name=f"Other List {uuid.uuid4().hex[:8]}",
        description="User B campaign test list",
    )

    own_channel = Channel(
        user_id=other_user_id,
        name=f"Other Channel {uuid.uuid4().hex[:8]}",
        channel_type="messaging",
        provider_name="msg91",
        is_active=True,
        capabilities={},
    )

    db_session.add_all([own_list, own_channel])
    db_session.flush()

    own_provider = ProviderAccount(
        user_id=other_user_id,
        channel_id=own_channel.id,
        provider_key="msg91",
        display_name="User B Test Provider",
        config={},
        is_active=True,
    )

    db_session.add(own_provider)
    db_session.flush()

    own_resources = {
        "contact_list_id": str(own_list.id),
        "channel_id": str(own_channel.id),
        "provider_account_id": str(own_provider.id),
    }

    # Each request uses two User B resources and one User A resource.
    foreign_resource_cases = [
        (
            "contact_list_id",
            "Contact list not found",
        ),
        (
            "channel_id",
            "Channel not found or inactive",
        ),
        (
            "provider_account_id",
            "Provider account not found or inactive",
        ),
    ]

    for foreign_field, expected_detail in foreign_resource_cases:
        payload = campaign_payload(own_resources)
        payload[foreign_field] = campaign_resources[foreign_field]

        response = client.post(
            "/api/v1/campaigns/",
            headers=other_headers,
            json=payload,
        )

        assert response.status_code == 400, (
            f"Foreign {foreign_field} was not rejected: {response.text}"
        )
        assert response.json()["detail"] == expected_detail

    # User A's resources remain accessible to User A.
    owner_list = client.get(
        "/api/v1/contact-lists/",
        headers=auth_headers,
    )
    assert owner_list.status_code == 200


def test_analytics_rejects_campaign_owned_by_another_user(
    client,
    auth_headers,
    campaign_resources,
):
    campaign = create_test_campaign(
        client,
        auth_headers,
        campaign_resources,
    )

    email = f"other_analytics_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Other Analytics User",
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

    response = client.get(
        f"/api/v1/analytics/campaigns/{campaign['id']}",
        headers=other_headers,
    )

    assert response.status_code == 404


def test_delivery_history_is_isolated_between_users(
    client,
    db_session,
    auth_headers,
    recipient_resources,
):
    campaign = recipient_resources["campaign"]

    delivery = Delivery(
        campaign_id=campaign["id"],
        contact_id=recipient_resources["contact_id"],
        status="sent",
        attempt_count=1,
        provider_message_id="isolation-test-message",
        provider_response={},
    )
    db_session.add(delivery)
    db_session.flush()

    email = f"other_delivery_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Other Delivery User",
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

    # User B's general delivery history must not expose User A's delivery.
    other_history = client.get(
        "/api/v1/deliveries/",
        headers=other_headers,
    )
    assert other_history.status_code == 200, other_history.text
    assert other_history.json()["total"] == 0
    assert other_history.json()["items"] == []

    # Filtering by User A's campaign ID must not bypass ownership filtering.
    other_filtered = client.get(
        f"/api/v1/deliveries/?campaign_id={campaign['id']}",
        headers=other_headers,
    )
    assert other_filtered.status_code == 200, other_filtered.text
    assert other_filtered.json()["total"] == 0
    assert other_filtered.json()["items"] == []

    # The owner can still see the delivery and its analytics.
    owner_history = client.get(
        f"/api/v1/deliveries/?campaign_id={campaign['id']}",
        headers=auth_headers,
    )
    assert owner_history.status_code == 200, owner_history.text
    assert owner_history.json()["total"] == 1
    assert owner_history.json()["items"][0]["id"] == str(delivery.id)

    owner_analytics = client.get(
        f"/api/v1/analytics/campaigns/{campaign['id']}",
        headers=auth_headers,
    )
    assert owner_analytics.status_code == 200, owner_analytics.text
    assert owner_analytics.json()["total_deliveries"] == 1
    assert owner_analytics.json()["sent"] == 1


def test_finalize_campaign_fails_with_zero_deliveries(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign = activate_campaign(
        db_session,
        recipient_resources["campaign"]["id"],
    )

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "failed"
    assert campaign.status == "failed"


def test_finalize_campaign_fails_when_all_deliveries_skipped(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign = activate_campaign(
        db_session,
        recipient_resources["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        recipient_resources["contact_id"],
    )

    delivery.status = "skipped"
    db_session.flush()

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "failed"
    assert campaign.status == "failed"


def test_finalize_campaign_fails_when_all_deliveries_failed(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign = activate_campaign(
        db_session,
        recipient_resources["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        recipient_resources["contact_id"],
    )

    delivery.status = "failed"
    db_session.flush()

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "failed"
    assert campaign.status == "failed"


def test_finalize_campaign_remains_running_with_processing_deliveries(
    db_session,
    recipient_resources,
    delivery_session_binding,
):
    campaign = activate_campaign(
        db_session,
        recipient_resources["campaign"]["id"],
    )

    delivery_service.prepare_campaign_deliveries(
        db_session,
        campaign,
    )

    delivery = get_delivery(
        db_session,
        campaign.id,
        recipient_resources["contact_id"],
    )

    delivery.status = "processing"
    db_session.flush()

    result = delivery_service.finalize_campaign(
        db_session,
        campaign,
    )

    assert result == "running"
    assert campaign.status == "running"
