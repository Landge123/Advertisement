import phonenumbers
from phonenumbers import NumberParseException

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.contact import Contact
from app.schemas.contact import ContactCreate, ContactUpdate
from app.modules.consent.service import add_attested_whatsapp_consents


def normalize_phone_number(phone: str | None) -> str | None:
    if phone is None:
        return None

    phone = phone.strip()

    if not phone:
        return None

    try:
        parsed = phonenumbers.parse(phone, "IN")
    except NumberParseException:
        raise ValueError("Invalid phone number")

    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Invalid phone number")

    return phonenumbers.format_number(
        parsed,
        phonenumbers.PhoneNumberFormat.E164,
    )


def create_contact(
    db: Session,
    contact_data: ContactCreate,
    user_id,
) -> Contact:
    phone = normalize_phone_number(contact_data.phone_number)

    contact = Contact(
        user_id=user_id,
        full_name=contact_data.full_name,
        phone_number=phone,
        email=str(contact_data.email).lower() if contact_data.email else None,
        custom_fields=contact_data.custom_fields,
    )

    try:
        db.add(contact)
        db.flush()

        add_attested_whatsapp_consents(
            db,
            contact,
            user_id,
            source="user_attested_contact_entry",
        )

        db.commit()
        db.refresh(contact)
        return contact
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact with this phone number already exists in your workspace"
        )


def get_contact(
    db: Session,
    contact_id,
    user_id,
) -> Contact | None:
    return db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.user_id == user_id,
        )
    )


def get_contacts(
    db: Session,
    user_id,
    skip: int = 0,
    limit: int = 50,
    search: str | None = None,
) -> list[Contact]:
    query = select(Contact).where(
        Contact.user_id == user_id,
    )

    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            Contact.full_name.ilike(term)
            | Contact.phone_number.ilike(term)
            | Contact.email.ilike(term)
        )

    query = query.order_by(Contact.created_at.desc())
    query = query.offset(skip).limit(limit)

    return list(db.scalars(query).all())


def update_contact(
    db: Session,
    contact: Contact,
    update_data: ContactUpdate,
) -> Contact:
    updates = update_data.model_dump(exclude_unset=True)

    if "phone_number" in updates:
        updates["phone_number"] = normalize_phone_number(
            updates["phone_number"]
        )

    if "email" in updates and updates["email"] is not None:
        updates["email"] = str(updates["email"]).lower()

    for field, value in updates.items():
        setattr(contact, field, value)

    try:
        db.commit()
        db.refresh(contact)
        return contact
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact with this phone number already exists in your workspace"
        )


def delete_contact(db: Session, contact: Contact) -> None:
    contact.is_active = False
    db.commit()
