from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.integrations.messaging.whatsapp.provider_factory import (
    get_whatsapp_provider,
    ProviderConfigurationError,
)
from app.integrations.messaging.whatsapp.mock.client import (
    MockWhatsAppClient,
)


class FakeDB:
    def __init__(self, channel, account):
        self.channel = channel
        self.account = account

    def get(self, model, object_id):
        if object_id == self.channel.id:
            return self.channel

        if object_id == self.account.id:
            return self.account

        return None


def make_provider_setup():
    channel = SimpleNamespace(
        id="channel-1",
        user_id="owner-1",
        is_active=True,
    )

    account = SimpleNamespace(
        user_id="owner-1",
        id="account-1",
        channel_id="channel-1",
        provider_key="mock",
        is_active=True,
    )

    campaign = SimpleNamespace(
        channel_id="channel-1",
        created_by="owner-1",
        provider_account_id="account-1",
    )

    return FakeDB(channel, account), campaign


def test_mock_provider_allowed_outside_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()

    provider = get_whatsapp_provider(db, campaign)

    assert isinstance(provider, MockWhatsAppClient)


def test_mock_provider_rejected_in_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")

    db, campaign = make_provider_setup()

    with pytest.raises(ProviderConfigurationError):
        get_whatsapp_provider(db, campaign)


def test_provider_rejects_inactive_channel(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()
    db.channel.is_active = False

    with pytest.raises(ProviderConfigurationError):
        get_whatsapp_provider(db, campaign)


def test_provider_rejects_mismatched_channel(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()
    db.account.channel_id = "another-channel"

    with pytest.raises(ProviderConfigurationError):
        get_whatsapp_provider(db, campaign)


def test_provider_rejects_channel_owned_by_another_user(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()
    db.channel.user_id = "another-user"

    with pytest.raises(ProviderConfigurationError, match='campaign owner'):
        get_whatsapp_provider(db, campaign)


def test_provider_rejects_account_owned_by_another_user(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()
    db.account.user_id = "another-user"

    with pytest.raises(ProviderConfigurationError, match='campaign owner'):
        get_whatsapp_provider(db, campaign)


def test_msg91_provider_uses_decrypted_account_credentials(monkeypatch):
    from cryptography.fernet import Fernet

    from app.core.credential_encryption import encrypt_provider_credentials
    from app.integrations.messaging.whatsapp.msg91.config import MSG91Config

    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    db, campaign = make_provider_setup()
    db.account.provider_key = "msg91"
    db.account.config = encrypt_provider_credentials({
        "authkey": "account-specific-authkey",
        "integrated_number": "919876543210",
    })

    captured = {}

    def fake_factory(config):
        captured["config"] = config
        return "fake-msg91-client"

    provider = get_whatsapp_provider(
        db,
        campaign,
        msg91_client_factory=fake_factory,
    )

    assert provider == "fake-msg91-client"
    assert captured["config"] == MSG91Config(
        authkey="account-specific-authkey",
        integrated_number="919876543210",
    )


def test_msg91_provider_rejects_unencrypted_account_config(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")

    db, campaign = make_provider_setup()
    db.account.provider_key = "msg91"
    db.account.config = {
        "authkey": "plaintext-should-not-be-used",
        "integrated_number": "919876543210",
    }

    with pytest.raises(
        ProviderConfigurationError,
        match="credentials are missing, invalid, or cannot be decrypted",
    ):
        get_whatsapp_provider(db, campaign)


def test_msg91_provider_rejects_credentials_from_another_encryption_key(monkeypatch):
    from cryptography.fernet import Fernet

    from app.core.credential_encryption import encrypt_provider_credentials

    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    db, campaign = make_provider_setup()
    db.account.provider_key = "msg91"
    db.account.config = encrypt_provider_credentials({
        "authkey": "account-authkey",
        "integrated_number": "919876543210",
    })

    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    with pytest.raises(ProviderConfigurationError):
        get_whatsapp_provider(db, campaign)


@pytest.mark.parametrize(
    "credentials",
    [
        {"integrated_number": "919876543210"},
        {"authkey": "valid-authkey", "integrated_number": ""},
        {"authkey": 123, "integrated_number": "919876543210"},
        {"authkey": "valid-authkey", "integrated_number": 919876543210},
    ],
)
def test_msg91_provider_rejects_malformed_decrypted_credentials(
    monkeypatch,
    credentials,
):
    from cryptography.fernet import Fernet

    from app.core.credential_encryption import encrypt_provider_credentials

    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )

    db, campaign = make_provider_setup()
    db.account.provider_key = "msg91"
    db.account.config = encrypt_provider_credentials(credentials)

    with pytest.raises(
        ProviderConfigurationError,
        match="credentials are missing, invalid, or cannot be decrypted",
    ):
        get_whatsapp_provider(db, campaign)
