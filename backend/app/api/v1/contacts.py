
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.contacts.service import (
    create_contact,
    get_contact,
    get_contacts,
    update_contact,
    delete_contact,
)
from app.schemas.contact import (
    ContactCreate,
    ContactUpdate,
    ContactResponse,
)

router = APIRouter(
    prefix="/contacts",
    tags=["Contacts"],
    dependencies=[Depends(get_current_user)],
)


@router.post(
    "/",
    response_model=ContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_contact(
    contact_data: ContactCreate,
    db: Session = Depends(get_db),
):
    try:
        return create_contact(db, contact_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/", response_model=list[ContactResponse])
def list_contacts(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    search: str | None = None,
    db: Session = Depends(get_db),
):
    return get_contacts(db, skip, limit, search)


@router.get("/{contact_id}", response_model=ContactResponse)
def read_contact(
    contact_id: UUID,
    db: Session = Depends(get_db),
):
    contact = get_contact(db, contact_id)

    if not contact or not contact.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact not found",
        )

    return contact


@router.patch("/{contact_id}", response_model=ContactResponse)
def edit_contact(
    contact_id: UUID,
    update_data: ContactUpdate,
    db: Session = Depends(get_db),
):
    contact = get_contact(db, contact_id)

    if not contact or not contact.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact not found",
        )

    try:
        return update_contact(db, contact, update_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_contact(
    contact_id: UUID,
    db: Session = Depends(get_db),
):
    contact = get_contact(db, contact_id)

    if not contact or not contact.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact not found",
        )

    delete_contact(db, contact)
    return None
