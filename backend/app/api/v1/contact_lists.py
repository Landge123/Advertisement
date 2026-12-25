from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.contacts.contact_list_service import (
    create_contact_list,
    get_contact_list,
    get_contact_lists,
    update_contact_list,
    delete_contact_list,
    add_contact_to_list,
    remove_contact_from_list,
    get_contacts_in_list,
)
from app.schemas.contact import ContactResponse
from app.schemas.contact_list import (
    ContactListCreate,
    ContactListUpdate,
    ContactListResponse,
    ContactListMemberAdd,
)


router = APIRouter(
    prefix="/contact-lists",
    tags=["Contact Lists"],
)


@router.post(
    "/",
    response_model=ContactListResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_contact_list(
    list_data: ContactListCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        return create_contact_list(db, list_data, current_user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/", response_model=list[ContactListResponse])
def list_all_contact_lists(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return get_contact_lists(db, current_user.id)


@router.get("/{contact_list_id}", response_model=ContactListResponse)
def read_contact_list(
    contact_list_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    contact_list = get_contact_list(db, contact_list_id, current_user.id)

    if not contact_list:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact list not found",
        )

    return contact_list


@router.patch(
    "/{contact_list_id}",
    response_model=ContactListResponse,
)
def edit_contact_list(
    contact_list_id: UUID,
    update_data: ContactListUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    contact_list = get_contact_list(db, contact_list_id, current_user.id)

    if not contact_list:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact list not found",
        )

    try:
        return update_contact_list(db, contact_list, update_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.delete(
    "/{contact_list_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_contact_list(
    contact_list_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    contact_list = get_contact_list(db, contact_list_id, current_user.id)

    if not contact_list:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact list not found",
        )

    delete_contact_list(db, contact_list)
    return None


@router.post(
    "/{contact_list_id}/contacts",
    status_code=status.HTTP_201_CREATED,
)
def add_contact(
    contact_list_id: UUID,
    member_data: ContactListMemberAdd,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        membership = add_contact_to_list(
            db,
            contact_list_id,
            member_data.contact_id,
            current_user.id,
        )
        return {
            "message": "Contact added to list successfully",
            "membership_id": membership.id,
        }
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/{contact_list_id}/contacts",
    response_model=list[ContactResponse],
)
def list_contacts_in_contact_list(
    contact_list_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        return get_contacts_in_list(
            db,
            contact_list_id,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


@router.delete(
    "/{contact_list_id}/contacts/{contact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_contact(
    contact_list_id: UUID,
    contact_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        remove_contact_from_list(
            db,
            contact_list_id,
            contact_id,
            current_user.id,
        )
        return None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
