
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.channel import Channel
from app.models.contact import Contact
from app.models.suppression import Suppression


def add_to_suppression_list(
    db: Session,
    contact_id,
    channel_id,
    reason: str,
    source: str,
    user_id,
) -> Suppression:
    contact = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.user_id == user_id,
        )
    )

    if not contact:
        raise ValueError("Contact not found")

    channel = db.scalar(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.user_id == user_id,
        )
    )

    if not channel:
        raise ValueError("Channel not found")

    if not reason.strip():
        raise ValueError("Suppression reason cannot be empty")

    if not source.strip():
        raise ValueError("Suppression source cannot be empty")

    existing = db.scalar(
        select(Suppression).where(
            Suppression.contact_id == contact_id,
            Suppression.channel_id == channel_id,
        )
    )

    if existing:
        raise ValueError("Contact is already suppressed for this channel")

    suppression = Suppression(
        contact_id=contact_id,
        channel_id=channel_id,
        reason=reason.strip(),
        source=source.strip(),
    )

    try:
        db.add(suppression)
        db.commit()
        db.refresh(suppression)
        return suppression
    except IntegrityError:
        db.rollback()
        raise ValueError("Contact is already suppressed for this channel")


def get_suppression_records(
    db: Session,
    user_id,
    contact_id=None,
) -> list[Suppression]:
    query = (
        select(Suppression)
        .join(Contact, Contact.id == Suppression.contact_id)
        .where(Contact.user_id == user_id)
        .order_by(Suppression.added_at.desc())
    )

    if contact_id is not None:
        query = query.where(
            Suppression.contact_id == contact_id
        )

    return list(db.scalars(query).all())


def remove_from_suppression_list(
    db: Session,
    contact_id,
    channel_id,
    user_id,
) -> None:
    suppression = db.scalar(
        select(Suppression)
        .join(Contact, Contact.id == Suppression.contact_id)
        .join(Channel, Channel.id == Suppression.channel_id)
        .where(
            Suppression.contact_id == contact_id,
            Suppression.channel_id == channel_id,
            Contact.user_id == user_id,
            Channel.user_id == user_id,
        )
    )

    if not suppression:
        raise ValueError("Suppression record not found")

    db.delete(suppression)
    db.commit()


def is_contact_suppressed(
    db: Session,
    contact_id,
    channel_id,
    user_id,
) -> bool:
    query = (
        select(Suppression.id)
        .join(Contact, Contact.id == Suppression.contact_id)
        .join(Channel, Channel.id == Suppression.channel_id)
        .where(
            Suppression.contact_id == contact_id,
            Suppression.channel_id == channel_id,
            Contact.user_id == user_id,
            Channel.user_id == user_id,
        )
    )

    return db.scalar(query) is not None
