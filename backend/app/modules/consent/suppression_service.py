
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
) -> Suppression:
    contact = db.get(Contact, contact_id)

    if not contact:
        raise ValueError("Contact not found")

    channel = db.get(Channel, channel_id)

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
    contact_id=None,
) -> list[Suppression]:
    query = select(Suppression).order_by(
        Suppression.added_at.desc()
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
) -> None:
    suppression = db.scalar(
        select(Suppression).where(
            Suppression.contact_id == contact_id,
            Suppression.channel_id == channel_id,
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
) -> bool:
    query = select(Suppression.id).where(
        Suppression.contact_id == contact_id,
        Suppression.channel_id == channel_id,
    )

    return db.scalar(query) is not None
