from sqlalchemy import select, exists
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.channel import Channel
from app.models.contact import Contact
from app.models.contact_list import ContactList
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

    Uses one SQL query for recipient and eligibility data.
    """

    has_valid_consent = exists(
        select(1).where(
            ConsentRecord.contact_id == Contact.id,
            ConsentRecord.channel_id == campaign.channel_id,
            Channel.id == ConsentRecord.channel_id,
            Channel.user_id == campaign.created_by,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
    )

    is_suppressed = exists(
        select(1).where(
            Suppression.contact_id == Contact.id,
            Suppression.channel_id == campaign.channel_id,
            Channel.id == Suppression.channel_id,
            Channel.user_id == campaign.created_by,
        )
    )

    query = (
        select(
            Contact,
            has_valid_consent.label("has_valid_consent"),
            is_suppressed.label("is_suppressed"),
        )
        .join(
            ContactListMember,
            ContactListMember.contact_id == Contact.id,
        )
        .join(
            ContactList,
            ContactList.id == ContactListMember.contact_list_id,
        )
        .where(
            ContactList.id == campaign.contact_list_id,
            ContactList.user_id == campaign.created_by,
            ContactListMember.contact_list_id
            == campaign.contact_list_id,
            Contact.user_id == campaign.created_by,
        )
        .order_by(Contact.created_at.asc())
    )

    rows = db.execute(query).all()

    eligible = []
    excluded = []

    for contact, has_consent, suppressed in rows:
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

        if not has_consent:
            reasons.append("missing_or_revoked_consent")

        if suppressed:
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
        "total_contacts": len(rows),
        "eligible_count": len(eligible),
        "excluded_count": len(excluded),
        "eligible": eligible,
        "excluded": excluded,
    }
