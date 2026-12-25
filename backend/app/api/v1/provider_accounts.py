from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.credential_encryption import (
    CredentialEncryptionError,
    encrypt_provider_credentials,
)
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.channel import Channel
from app.models.provider_account import ProviderAccount
from app.schemas.provider_account import (
    ProviderAccountCreate,
    ProviderAccountUpdate,
    ProviderAccountResponse,
)


router = APIRouter(
    prefix="/provider-accounts",
    tags=["Provider Accounts"],
)


def prepare_provider_config(provider_key: str, config: dict) -> dict:
    """Validate provider credentials and encrypt MSG91 configuration."""
    provider_key = provider_key.strip().lower()

    if provider_key == "mock":
        return config or {}

    if provider_key != "msg91":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported provider.",
        )

    if not isinstance(config, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MSG91 configuration must be an object.",
        )

    required = {"authkey", "integrated_number"}
    if set(config) != required:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "MSG91 configuration must contain exactly "
                "authkey and integrated_number."
            ),
        )

    authkey = config.get("authkey")
    integrated_number = config.get("integrated_number")

    if not isinstance(authkey, str) or not authkey.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MSG91 authkey must be a non-empty string.",
        )

    if not isinstance(integrated_number, str) or not integrated_number.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MSG91 integrated_number must be a non-empty string.",
        )

    if len(authkey.strip()) > 512 or len(integrated_number.strip()) > 32:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MSG91 credential value exceeds the permitted length.",
        )

    try:
        return encrypt_provider_credentials({
            "authkey": authkey.strip(),
            "integrated_number": integrated_number.strip(),
        })
    except CredentialEncryptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Provider credential encryption is not configured correctly.",
        ) from exc


def reject_production_mock(provider_key: str) -> None:
    if (
        settings.APP_ENV == "production"
        and provider_key.strip().lower() == "mock"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mock providers cannot be configured in production.",
        )


@router.post(
    "/",
    response_model=ProviderAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_provider_account(
    data: ProviderAccountCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    reject_production_mock(data.provider_key)

    channel = db.scalar(
        select(Channel).where(
            Channel.id == data.channel_id,
            Channel.user_id == current_user.id,
        )
    )

    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Channel not found.",
        )

    if data.is_active and not channel.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot activate a provider account for an inactive channel.",
        )

    payload = data.model_dump()
    payload["config"] = prepare_provider_config(
        data.provider_key,
        payload.get("config") or {},
    )

    account = ProviderAccount(
        **payload,
        user_id=current_user.id,
    )
    db.add(account)
    db.commit()
    db.refresh(account)

    return account


@router.get("/", response_model=list[ProviderAccountResponse])
def list_provider_accounts(
    channel_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    query = (
        select(ProviderAccount)
        .where(ProviderAccount.user_id == current_user.id)
        .order_by(ProviderAccount.created_at.desc())
    )

    if channel_id is not None:
        owned_channel = db.scalar(
            select(Channel.id).where(
                Channel.id == channel_id,
                Channel.user_id == current_user.id,
            )
        )

        if owned_channel is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found.",
            )

        query = query.where(
            ProviderAccount.channel_id == channel_id
        )

    return list(db.scalars(query).all())


@router.get(
    "/{provider_account_id}",
    response_model=ProviderAccountResponse,
)
def read_provider_account(
    provider_account_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = db.scalar(
        select(ProviderAccount).where(
            ProviderAccount.id == provider_account_id,
            ProviderAccount.user_id == current_user.id,
        )
    )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Provider account not found.",
        )

    return account


@router.patch(
    "/{provider_account_id}",
    response_model=ProviderAccountResponse,
)
def update_provider_account(
    provider_account_id: UUID,
    data: ProviderAccountUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = db.scalar(
        select(ProviderAccount).where(
            ProviderAccount.id == provider_account_id,
            ProviderAccount.user_id == current_user.id,
        )
    )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Provider account not found.",
        )

    reject_production_mock(account.provider_key)

    updates = data.model_dump(exclude_unset=True)

    if "config" in updates:
        if updates["config"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provider configuration cannot be null.",
            )

        updates["config"] = prepare_provider_config(
            account.provider_key,
            updates["config"],
        )

    resulting_channel_id = updates.get("channel_id", account.channel_id)

    channel = db.scalar(
        select(Channel).where(
            Channel.id == resulting_channel_id,
            Channel.user_id == current_user.id,
        )
    )

    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Channel not found.",
        )

    resulting_active = updates.get("is_active", account.is_active)

    if resulting_active and not channel.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot activate a provider account for an inactive channel.",
        )

    for key, value in updates.items():
        setattr(account, key, value)

    db.commit()
    db.refresh(account)

    return account

