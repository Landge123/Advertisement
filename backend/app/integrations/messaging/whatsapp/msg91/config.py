from dataclasses import dataclass

from app.core.config import settings


class MSG91ConfigurationError(RuntimeError):
    """Raised when required MSG91 credentials are missing."""


@dataclass(frozen=True)
class MSG91Config:
    authkey: str
    integrated_number: str


def get_msg91_config() -> MSG91Config:
    authkey = settings.MSG91_AUTHKEY.strip()
    integrated_number = settings.MSG91_INTEGRATED_NUMBER.strip()

    missing = []

    if not authkey:
        missing.append("MSG91_AUTHKEY")

    if not integrated_number:
        missing.append("MSG91_INTEGRATED_NUMBER")

    if missing:
        raise MSG91ConfigurationError(
            f"Missing MSG91 configuration: {', '.join(missing)}"
        )

    return MSG91Config(
        authkey=authkey,
        integrated_number=integrated_number,
    )
