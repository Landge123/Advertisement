
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.suppression import Suppression
from app.models.user import User
from app.modules.consent.suppression_service import (
    add_to_suppression_list,
    get_suppression_records,
    remove_from_suppression_list,
    is_contact_suppressed,
)


router = APIRouter(
    prefix="/suppression",
    tags=["Suppression Management"],
    dependencies=[Depends(get_current_user)],
)


@router.post("/", status_code=status.HTTP_201_CREATED)
def add_suppression(
    contact_id: UUID,
    channel_id: UUID,
    reason: str,
    source: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return add_to_suppression_list(
            db,
            contact_id,
            channel_id,
            reason,
            source,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/")
def list_suppressions(
    contact_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_suppression_records(db, current_user.id, contact_id)


@router.delete(
    "/contact/{contact_id}/channel/{channel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_suppression(
    contact_id: UUID,
    channel_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        remove_from_suppression_list(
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

    return None


@router.get("/check")
def check_suppression(
    contact_id: UUID,
    channel_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {
        "contact_id": contact_id,
        "channel_id": channel_id,
        "is_suppressed": is_contact_suppressed(
            db,
            contact_id,
            channel_id,
            current_user.id,
        ),
    }
