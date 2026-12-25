from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.contact import Contact
from app.models.contact_list import ContactList
from app.models.contact_list_member import ContactListMember
from app.schemas.contact_list import (
    ContactListCreate,
    ContactListUpdate,
)


def create_contact_list(
    db: Session,
    list_data: ContactListCreate,
    user_id,
) -> ContactList:
    name = list_data.name.strip()

    if not name:
        raise ValueError("Contact list name cannot be empty")

    contact_list = ContactList(
        user_id=user_id,
        name=name,
        description=list_data.description,
    )

    try:
        db.add(contact_list)
        db.commit()
        db.refresh(contact_list)
        return contact_list
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact list with this name already exists in your workspace"
        )


def get_contact_list(
    db: Session,
    contact_list_id,
    user_id,
) -> ContactList | None:
    return db.scalar(
        select(ContactList).where(
            ContactList.id == contact_list_id,
            ContactList.user_id == user_id,
        )
    )


def get_contact_lists(
    db: Session,
    user_id,
) -> list[ContactList]:
    query = (
        select(ContactList)
        .where(ContactList.user_id == user_id)
        .order_by(ContactList.created_at.desc())
    )
    return list(db.scalars(query).all())


def update_contact_list(
    db: Session,
    contact_list: ContactList,
    update_data: ContactListUpdate,
) -> ContactList:
    updates = update_data.model_dump(exclude_unset=True)

    if "name" in updates:
        if updates["name"] is None or not updates["name"].strip():
            raise ValueError("Contact list name cannot be empty")
        updates["name"] = updates["name"].strip()

    for field, value in updates.items():
        setattr(contact_list, field, value)

    try:
        db.commit()
        db.refresh(contact_list)
        return contact_list
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact list with this name already exists in your workspace"
        )


def delete_contact_list(
    db: Session,
    contact_list: ContactList,
) -> None:
    db.delete(contact_list)
    db.commit()


def add_contact_to_list(
    db: Session,
    contact_list_id,
    contact_id,
    user_id,
) -> ContactListMember:
    contact_list = get_contact_list(db, contact_list_id, user_id)

    if not contact_list:
        raise ValueError("Contact list not found")

    contact = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.user_id == user_id,
            Contact.is_active.is_(True),
        )
    )

    if not contact:
        raise ValueError("Active contact not found")

    existing = db.scalar(
        select(ContactListMember).where(
            ContactListMember.contact_list_id == contact_list_id,
            ContactListMember.contact_id == contact_id,
        )
    )

    if existing:
        raise ValueError("Contact is already in this list")

    membership = ContactListMember(
        contact_list_id=contact_list_id,
        contact_id=contact_id,
    )

    db.add(membership)

    try:
        db.commit()
        db.refresh(membership)
        return membership
    except IntegrityError:
        db.rollback()
        raise ValueError("Unable to add contact to this list")


def remove_contact_from_list(
    db: Session,
    contact_list_id,
    contact_id,
    user_id,
) -> None:
    contact_list = get_contact_list(db, contact_list_id, user_id)

    if not contact_list:
        raise ValueError("Contact list not found")

    contact = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.user_id == user_id,
        )
    )

    if not contact:
        raise ValueError("Contact not found")

    membership = db.scalar(
        select(ContactListMember).where(
            ContactListMember.contact_list_id == contact_list_id,
            ContactListMember.contact_id == contact_id,
        )
    )

    if not membership:
        raise ValueError("Contact is not in this list")

    db.delete(membership)
    db.commit()


def get_contacts_in_list(
    db: Session,
    contact_list_id,
    user_id,
) -> list[Contact]:
    contact_list = get_contact_list(db, contact_list_id, user_id)

    if not contact_list:
        raise ValueError("Contact list not found")

    query = (
        select(Contact)
        .join(
            ContactListMember,
            ContactListMember.contact_id == Contact.id,
        )
        .where(
            ContactListMember.contact_list_id == contact_list_id,
            Contact.user_id == user_id,
            Contact.is_active.is_(True),
        )
        .order_by(Contact.full_name.asc())
    )

    return list(db.scalars(query).all())
