
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.consent import ConsentCreate, ConsentResponse
from app.modules.consent.service import (
    create_consent,
    get_contact_consents,
    revoke_consent,
)


router = APIRouter(
    prefix="/consents",
    tags=["Consent Management"],
    dependencies=[Depends(get_current_user)],
)


@router.post(
    "/",
    response_model=ConsentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_consent_endpoint(
    consent_data: ConsentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return create_consent(db, consent_data, current_user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/contact/{contact_id}",
    response_model=list[ConsentResponse],
)
def list_contact_consents(
    contact_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_contact_consents(db, contact_id, current_user.id)


@router.post(
    "/contact/{contact_id}/channel/{channel_id}/revoke",
    response_model=ConsentResponse,
)
def revoke_contact_consent(
    contact_id: UUID,
    channel_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return revoke_consent(
            db,
            contact_id,
            channel_id,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
