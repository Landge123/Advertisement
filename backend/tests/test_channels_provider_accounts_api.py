import uuid

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db
from app.core.config import settings
from app.core.credential_encryption import decrypt_provider_credentials
from app.models.provider_account import ProviderAccount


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
        app.state.test_db = db

        try:
            with TestClient(app) as test_client:
                yield test_client
        finally:
            app.dependency_overrides.clear()
            del app.state.test_db
            db.close()
            transaction.rollback()


def create_authenticated_user(client, prefix):
    email = f"{prefix}_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": f"{prefix} Workspace User",
            "password": password,
        },
    )
    assert registered.status_code == 201, registered.text

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text

    return {
        "Authorization": f"Bearer {logged_in.json()['access_token']}"
    }


def test_channels_and_provider_accounts_are_isolated_between_users(client):
    # Create two independent users.
    owner_headers = create_authenticated_user(client, "channel_owner")
    other_headers = create_authenticated_user(client, "channel_other")

    # User A creates a channel.
    channel_response = client.post(
        "/api/v1/channels/",
        headers=owner_headers,
        json={
            "name": f"Owner Channel {uuid.uuid4().hex[:8]}",
            "channel_type": "messaging",
            "provider_name": "mock",
            "capabilities": {},
            "is_active": True,
        },
    )
    assert channel_response.status_code == 201, channel_response.text
    channel_id = channel_response.json()["id"]

    # User A creates a provider account attached to that channel.
    account_response = client.post(
        "/api/v1/provider-accounts/",
        headers=owner_headers,
        json={
            "channel_id": channel_id,
            "provider_key": "mock",
            "display_name": f"Owner Account {uuid.uuid4().hex[:8]}",
            "config": {},
            "is_active": False,
        },
    )
    assert account_response.status_code == 201, account_response.text
    account_id = account_response.json()["id"]

    # User B must not see User A's channels.
    other_channels = client.get(
        "/api/v1/channels/",
        headers=other_headers,
    )
    assert other_channels.status_code == 200, other_channels.text
    assert all(item["id"] != channel_id for item in other_channels.json())

    # User B must not read or update User A's channel.
    assert client.get(
        f"/api/v1/channels/{channel_id}",
        headers=other_headers,
    ).status_code == 404

    assert client.patch(
        f"/api/v1/channels/{channel_id}",
        headers=other_headers,
        json={"name": "Unauthorized Channel Rename"},
    ).status_code == 404

    # User B must not see User A's provider accounts.
    other_accounts = client.get(
        "/api/v1/provider-accounts/",
        headers=other_headers,
    )
    assert other_accounts.status_code == 200, other_accounts.text
    assert all(item["id"] != account_id for item in other_accounts.json())

    # User B must not read or update User A's provider account.
    assert client.get(
        f"/api/v1/provider-accounts/{account_id}",
        headers=other_headers,
    ).status_code == 404

    assert client.patch(
        f"/api/v1/provider-accounts/{account_id}",
        headers=other_headers,
        json={"display_name": "Unauthorized Account Rename"},
    ).status_code == 404

    # User B must not filter provider accounts using User A's channel.
    assert client.get(
        f"/api/v1/provider-accounts/?channel_id={channel_id}",
        headers=other_headers,
    ).status_code == 404

    # User B must not create an account attached to User A's channel.
    cross_owner_account = client.post(
        "/api/v1/provider-accounts/",
        headers=other_headers,
        json={
            "channel_id": channel_id,
            "provider_key": "mock",
            "display_name": "Unauthorized Account",
            "config": {},
            "is_active": False,
        },
    )
    assert cross_owner_account.status_code == 404

    # User A must retain access to both original resources.
    owner_channel = client.get(
        f"/api/v1/channels/{channel_id}",
        headers=owner_headers,
    )
    assert owner_channel.status_code == 200
    assert owner_channel.json()["id"] == channel_id
    assert owner_channel.json()["name"] == channel_response.json()["name"]

    owner_account = client.get(
        f"/api/v1/provider-accounts/{account_id}",
        headers=owner_headers,
    )
    assert owner_account.status_code == 200
    assert owner_account.json()["id"] == account_id
    assert owner_account.json()["display_name"] == account_response.json()["display_name"]


def _create_msg91_channel(client, headers):
    response = client.post(
        "/api/v1/channels/",
        headers=headers,
        json={
            "name": f"MSG91 Test Channel {uuid.uuid4().hex[:8]}",
            "channel_type": "messaging",
            "provider_name": "msg91",
            "capabilities": {},
            "is_active": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _msg91_account_payload(channel_id):
    return {
        "channel_id": channel_id,
        "provider_key": "msg91",
        "display_name": "Encrypted MSG91 Test Account",
        "config": {
            "authkey": "dummy-test-authkey-never-real",
            "integrated_number": "919876543210",
        },
        "is_active": False,
    }


def test_msg91_account_credentials_are_encrypted_at_rest_and_hidden_from_api(
    client,
    monkeypatch,
):
    test_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        test_key,
    )

    headers = create_authenticated_user(client, "msg91_encryption")
    channel_id = _create_msg91_channel(client, headers)
    payload = _msg91_account_payload(channel_id)

    created = client.post(
        "/api/v1/provider-accounts/",
        headers=headers,
        json=payload,
    )

    assert created.status_code == 201, created.text
    account_id = created.json()["id"]

    # The API response must not expose configuration or credential values.
    response_text = created.text.lower()
    assert "config" not in created.json()
    assert payload["config"]["authkey"].lower() not in response_text
    assert payload["config"]["integrated_number"] not in response_text

    # Inspect the actual database record.
    db = client.app.state.test_db
    stored = db.get(ProviderAccount, uuid.UUID(account_id))

    assert stored is not None
    assert set(stored.config) == {"_encrypted"}

    ciphertext = stored.config["_encrypted"]
    assert isinstance(ciphertext, str)
    assert payload["config"]["authkey"] not in ciphertext
    assert payload["config"]["integrated_number"] not in ciphertext

    # The ciphertext must decrypt to the original account-specific values.
    decrypted = decrypt_provider_credentials(stored.config)
    assert decrypted == payload["config"]

    # Detail and list endpoints must not expose the credentials either.
    detail = client.get(
        f"/api/v1/provider-accounts/{account_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert "config" not in detail.json()
    assert payload["config"]["authkey"] not in detail.text

    listing = client.get(
        "/api/v1/provider-accounts/",
        headers=headers,
    )
    assert listing.status_code == 200

    listed = next(item for item in listing.json() if item["id"] == account_id)
    assert "config" not in listed
    assert payload["config"]["authkey"] not in listing.text


def test_msg91_account_rejects_missing_credentials(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    headers = create_authenticated_user(client, "msg91_missing_credentials")
    channel_id = _create_msg91_channel(client, headers)

    payload = _msg91_account_payload(channel_id)
    payload["config"] = {"authkey": "dummy-test-authkey"}

    response = client.post(
        "/api/v1/provider-accounts/",
        headers=headers,
        json=payload,
    )

    assert response.status_code == 422
    assert "exactly authkey and integrated_number" in response.json()["detail"]


def test_msg91_account_rejects_creation_without_encryption_key(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        "",
    )

    headers = create_authenticated_user(client, "msg91_missing_key")
    channel_id = _create_msg91_channel(client, headers)

    response = client.post(
        "/api/v1/provider-accounts/",
        headers=headers,
        json=_msg91_account_payload(channel_id),
    )

    assert response.status_code == 503
    assert "encryption" in response.json()["detail"].lower()


def test_msg91_account_update_reencrypts_credentials_and_hides_them(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    headers = create_authenticated_user(client, "msg91_update")
    channel_id = _create_msg91_channel(client, headers)

    created = client.post(
        "/api/v1/provider-accounts/",
        headers=headers,
        json=_msg91_account_payload(channel_id),
    )
    assert created.status_code == 201, created.text

    account_id = created.json()["id"]
    replacement = {
        "authkey": "replacement-dummy-authkey",
        "integrated_number": "919999999999",
    }

    updated = client.patch(
        f"/api/v1/provider-accounts/{account_id}",
        headers=headers,
        json={"config": replacement},
    )

    assert updated.status_code == 200, updated.text
    assert "config" not in updated.json()
    assert replacement["authkey"] not in updated.text

    stored = client.app.state.test_db.get(
        ProviderAccount,
        uuid.UUID(account_id),
    )
    assert decrypt_provider_credentials(stored.config) == replacement
