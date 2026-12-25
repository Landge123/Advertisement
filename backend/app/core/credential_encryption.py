import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class CredentialEncryptionError(RuntimeError):
    """Raised when provider credentials cannot be safely encrypted or decrypted."""


_ENCRYPTED_FIELD = "_encrypted"


def _get_fernet() -> Fernet:
    key = settings.MSG91_CREDENTIALS_ENCRYPTION_KEY.strip()

    if not key:
        raise CredentialEncryptionError(
            "MSG91_CREDENTIALS_ENCRYPTION_KEY is not configured."
        )

    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise CredentialEncryptionError(
            "MSG91_CREDENTIALS_ENCRYPTION_KEY is invalid. "
            "Generate a valid Fernet key."
        ) from exc


def encrypt_provider_credentials(credentials: dict[str, Any]) -> dict[str, str]:
    """Encrypt an entire provider credential dictionary for JSONB storage."""
    if not isinstance(credentials, dict):
        raise CredentialEncryptionError(
            "Provider credentials must be a dictionary."
        )

    if _ENCRYPTED_FIELD in credentials:
        raise CredentialEncryptionError(
            "Plaintext credentials must not contain the reserved _encrypted field."
        )

    try:
        plaintext = json.dumps(
            credentials,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        token = _get_fernet().encrypt(plaintext).decode("ascii")
    except (TypeError, ValueError) as exc:
        raise CredentialEncryptionError(
            "Provider credentials could not be serialized."
        ) from exc

    return {_ENCRYPTED_FIELD: token}


def decrypt_provider_credentials(stored_config: dict[str, Any]) -> dict[str, Any]:
    """Decrypt a provider credential dictionary previously encrypted by this module."""
    if not isinstance(stored_config, dict):
        raise CredentialEncryptionError(
            "Stored provider configuration must be a dictionary."
        )

    token = stored_config.get(_ENCRYPTED_FIELD)

    if not isinstance(token, str) or not token:
        raise CredentialEncryptionError(
            "Provider credentials are missing or are not encrypted."
        )

    try:
        plaintext = _get_fernet().decrypt(token.encode("ascii"))
        credentials = json.loads(plaintext.decode("utf-8"))
    except InvalidToken as exc:
        raise CredentialEncryptionError(
            "Provider credentials could not be decrypted. "
            "The encryption key may be incorrect or the stored data may be corrupted."
        ) from exc
    except (UnicodeEncodeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CredentialEncryptionError(
            "Stored provider credentials are invalid or corrupted."
        ) from exc

    if not isinstance(credentials, dict):
        raise CredentialEncryptionError(
            "Decrypted provider credentials must be a dictionary."
        )

    return credentials
