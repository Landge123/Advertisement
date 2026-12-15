
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.channel import Channel
from app.models.contact import Contact
from app.models.consent import ConsentRecord
from app.schemas.consent import ConsentCreate


def create_consent(
    db: Session,
    consent_data: ConsentCreate,
) -> ConsentRecord:
    contact = db.get(Contact, consent_data.contact_id)

    if not contact or not contact.is_active:
        raise ValueError("Active contact not found")

    channel = db.get(Channel, consent_data.channel_id)

    if not channel:
        raise ValueError("Channel not found")

    if not channel.is_active:
        raise ValueError("Channel is inactive")

    if consent_data.status != "granted":
        raise ValueError("New consent must have granted status")

    existing = db.scalar(
        select(ConsentRecord).where(
            ConsentRecord.contact_id == consent_data.contact_id,
            ConsentRecord.channel_id == consent_data.channel_id,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
    )

    if existing:
        raise ValueError("Active consent already exists")

    consent = ConsentRecord(
        contact_id=consent_data.contact_id,
        channel_id=consent_data.channel_id,
        status="granted",
        source=consent_data.source.strip(),
        evidence_reference=consent_data.evidence_reference,
        metadata_json=consent_data.metadata_json,
    )

    db.add(consent)
    db.commit()
    db.refresh(consent)

    return consent


def get_contact_consents(
    db: Session,
    contact_id,
) -> list[ConsentRecord]:
    query = (
        select(ConsentRecord)
        .where(ConsentRecord.contact_id == contact_id)
        .order_by(ConsentRecord.captured_at.desc())
    )

    return list(db.scalars(query).all())


def revoke_consent(
    db: Session,
    contact_id,
    channel_id,
) -> ConsentRecord:
    consent = db.scalar(
        select(ConsentRecord)
        .where(
            ConsentRecord.contact_id == contact_id,
            ConsentRecord.channel_id == channel_id,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
        .order_by(ConsentRecord.captured_at.desc())
    )

    if not consent:
        raise ValueError("Active consent not found")

    consent.status = "revoked"
    consent.revoked_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(consent)

    return consent
