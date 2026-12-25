import pytest
from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.credential_encryption import (
    CredentialEncryptionError,
    decrypt_provider_credentials,
    encrypt_provider_credentials,
)


@pytest.fixture
def encryption_key(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        key,
    )
    return key


def test_encrypt_and_decrypt_provider_credentials(encryption_key):
    credentials = {
        "authkey": "test-auth-key",
        "integrated_number": "919876543210",
    }

    encrypted = encrypt_provider_credentials(credentials)

    assert set(encrypted) == {"_encrypted"}
    assert "test-auth-key" not in str(encrypted)
    assert "919876543210" not in str(encrypted)
    assert decrypt_provider_credentials(encrypted) == credentials


def test_encryption_requires_configured_key(monkeypatch):
    monkeypatch.setattr(
        settings,
        "MSG91_CREDENTIALS_ENCRYPTION_KEY",
        "",
    )

    with pytest.raises(CredentialEncryptionError, match="not configured"):
        encrypt_provider_credentials({"authkey": "test"})


def test_decryption_rejects_missing_encrypted_field(encryption_key):
    with pytest.raises(CredentialEncryptionError, match="missing or are not encrypted"):
        decrypt_provider_credentials({"authkey": "plaintext"})


def test_decryption_rejects_tampered_ciphertext(encryption_key):
    encrypted = encrypt_provider_credentials({"authkey": "test"})
    token = encrypted["_encrypted"]
    encrypted["_encrypted"] = token[:-2] + "AA"

    with pytest.raises(CredentialEncryptionError):
        decrypt_provider_credentials(encrypted)


def test_decryption_rejects_wrong_key(encryption_key):
    encrypted = encrypt_provider_credentials({"authkey": "test"})

    other_key = Fernet.generate_key().decode("ascii")
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(
            settings,
            "MSG91_CREDENTIALS_ENCRYPTION_KEY",
            other_key,
        )
        with pytest.raises(CredentialEncryptionError):
            decrypt_provider_credentials(encrypted)
    finally:
        monkeypatch.undo()


def test_encryption_rejects_reserved_field(encryption_key):
    with pytest.raises(CredentialEncryptionError, match="reserved"):
        encrypt_provider_credentials({"_encrypted": "not-allowed"})


def test_encryption_rejects_non_dictionary(encryption_key):
    with pytest.raises(CredentialEncryptionError, match="dictionary"):
        encrypt_provider_credentials(["not", "a", "dictionary"])
