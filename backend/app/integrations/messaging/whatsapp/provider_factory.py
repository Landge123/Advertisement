from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.credential_encryption import (
    CredentialEncryptionError,
    decrypt_provider_credentials,
)
from app.models.campaign import Campaign
from app.models.channel import Channel
from app.models.provider_account import ProviderAccount

from app.integrations.messaging.whatsapp.msg91.client import MSG91Client
from app.integrations.messaging.whatsapp.msg91.config import (
    MSG91ConfigurationError,
    get_msg91_config,
)
from app.integrations.messaging.whatsapp.mock.client import MockWhatsAppClient


class ProviderConfigurationError(RuntimeError):
    """Raised when a campaign provider configuration is invalid."""


def get_whatsapp_provider(
    db: Session,
    campaign: Campaign,
    msg91_client_factory=None,
):
    channel = db.get(Channel, campaign.channel_id)

    if channel is None or not channel.is_active:
        raise ProviderConfigurationError(
            "Campaign channel is missing or inactive."
        )

    if channel.user_id != campaign.created_by:
        raise ProviderConfigurationError(
            "Campaign channel does not belong to the campaign owner."
        )

    provider_account = db.get(
        ProviderAccount,
        campaign.provider_account_id,
    )

    if provider_account is None or not provider_account.is_active:
        raise ProviderConfigurationError(
            "Campaign provider account is missing or inactive."
        )

    if provider_account.user_id != campaign.created_by:
        raise ProviderConfigurationError(
            "Provider account does not belong to the campaign owner."
        )

    if provider_account.channel_id != channel.id:
        raise ProviderConfigurationError(
            "Provider account does not belong to the campaign channel."
        )

    provider_key = provider_account.provider_key.strip().lower()

    if provider_key == "mock":
        if settings.APP_ENV == "production":
            raise ProviderConfigurationError(
                "Mock provider execution is disabled in production."
            )

        return MockWhatsAppClient()

    if provider_key == "msg91":
        try:
            credentials = decrypt_provider_credentials(
                provider_account.config
            )
            msg91_config = get_msg91_config(credentials)
        except (CredentialEncryptionError, KeyError, TypeError, MSG91ConfigurationError) as exc:
            raise ProviderConfigurationError(
                "MSG91 provider credentials are missing, invalid, or cannot be decrypted."
            ) from exc

        factory = msg91_client_factory or MSG91Client
        return factory(config=msg91_config)

    raise ProviderConfigurationError(
        f"Unsupported WhatsApp provider: {provider_key}"
    )
