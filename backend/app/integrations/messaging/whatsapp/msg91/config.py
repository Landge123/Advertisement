from dataclasses import dataclass, field

from app.core.config import settings


class MSG91ConfigurationError(RuntimeError):
    """Raised when required MSG91 credentials are missing."""


@dataclass(frozen=True)
class MSG91Config:
    authkey: str = field(repr=False)
    integrated_number: str


def get_msg91_config(credentials: dict | None = None) -> MSG91Config:
    """Build MSG91 config from explicit account credentials.

    The no-argument form remains available for legacy tests and callers.
    Campaign provider execution uses explicit account-specific credentials.
    """
    if credentials is None:
        authkey = settings.MSG91_AUTHKEY.strip()
        integrated_number = settings.MSG91_INTEGRATED_NUMBER.strip()
    else:
        authkey = credentials.get("authkey", "")
        integrated_number = credentials.get("integrated_number", "")

        if isinstance(authkey, str):
            authkey = authkey.strip()
        if isinstance(integrated_number, str):
            integrated_number = integrated_number.strip()

    missing = []

    if credentials is None:
        authkey_name = "MSG91_AUTHKEY"
        integrated_number_name = "MSG91_INTEGRATED_NUMBER"
    else:
        authkey_name = "authkey"
        integrated_number_name = "integrated_number"

    if not authkey:
        missing.append(authkey_name)

    if not integrated_number:
        missing.append(integrated_number_name)

    if missing:
        raise MSG91ConfigurationError(
            f"Missing MSG91 configuration: {', '.join(missing)}"
        )

    if not isinstance(authkey, str) or not isinstance(integrated_number, str):
        raise MSG91ConfigurationError(
            "MSG91 credentials must be strings."
        )

    return MSG91Config(
        authkey=authkey,
        integrated_number=integrated_number,
    )
