
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.contact_list_member import ContactListMember
from app.models.consent import ConsentRecord
from app.models.suppression import Suppression
from app.modules.contacts.service import normalize_phone_number


def get_campaign_recipient_eligibility(
    db: Session,
    campaign: Campaign,
) -> dict:
    """
    Return eligible and excluded recipients for a campaign.

    Eligibility requirements:
    - Contact belongs to the campaign's contact list.
    - Contact is active.
    - Contact has a valid phone number.
    - Contact has granted, non-revoked consent.
    - Contact is not suppressed for the campaign channel.
    """

    query = (
        select(Contact)
        .join(
            ContactListMember,
            ContactListMember.contact_id == Contact.id,
        )
        .where(
            ContactListMember.contact_list_id
            == campaign.contact_list_id
        )
        .order_by(Contact.created_at.asc())
    )

    contacts = list(db.scalars(query).all())

    if not contacts:
        return {
            "campaign_id": str(campaign.id),
            "total_contacts": 0,
            "eligible_count": 0,
            "excluded_count": 0,
            "eligible": [],
            "excluded": [],
        }

    contact_ids = [contact.id for contact in contacts]

    consent_query = select(
        ConsentRecord.contact_id
    ).where(
        ConsentRecord.contact_id.in_(contact_ids),
        ConsentRecord.channel_id == campaign.channel_id,
        ConsentRecord.status == "granted",
        ConsentRecord.revoked_at.is_(None),
    )

    valid_consent_ids = set(
        db.scalars(consent_query).all()
    )

    suppression_query = select(
        Suppression.contact_id
    ).where(
        Suppression.contact_id.in_(contact_ids),
        Suppression.channel_id == campaign.channel_id,
    )

    suppressed_ids = set(
        db.scalars(suppression_query).all()
    )

    eligible = []
    excluded = []

    for contact in contacts:
        reasons = []

        if not contact.is_active:
            reasons.append("inactive_contact")

        try:
            normalized_phone = normalize_phone_number(
                contact.phone_number
            )
        except ValueError:
            normalized_phone = None

        if normalized_phone is None:
            reasons.append("invalid_phone_number")

        if contact.id not in valid_consent_ids:
            reasons.append("missing_or_revoked_consent")

        if contact.id in suppressed_ids:
            reasons.append("suppressed")

        if reasons:
            excluded.append(
                {
                    "contact_id": str(contact.id),
                    "reasons": reasons,
                }
            )
        else:
            eligible.append(
                {
                    "contact_id": str(contact.id),
                    "phone_number": normalized_phone,
                    "full_name": contact.full_name,
                }
            )

    return {
        "campaign_id": str(campaign.id),
        "total_contacts": len(contacts),
        "eligible_count": len(eligible),
        "excluded_count": len(excluded),
        "eligible": eligible,
        "excluded": excluded,
    }
