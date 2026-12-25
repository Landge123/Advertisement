from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.channel import Channel
from app.models.contact_list import ContactList
from app.models.provider_account import ProviderAccount
from app.schemas.campaign import CampaignCreate

from datetime import datetime, timezone
from app.schemas.campaign import CampaignSchedule


def create_campaign(
    db: Session,
    campaign_data: CampaignCreate,
    user_id,
) -> Campaign:
    contact_list = db.scalar(
        select(ContactList).where(
            ContactList.id == campaign_data.contact_list_id,
            ContactList.user_id == user_id,
        )
    )

    if not contact_list:
        raise ValueError("Contact list not found")

    channel = db.scalar(
        select(Channel).where(
            Channel.id == campaign_data.channel_id,
            Channel.user_id == user_id,
        )
    )

    if not channel or not channel.is_active:
        raise ValueError("Channel not found or inactive")

    provider_account = db.scalar(
        select(ProviderAccount).where(
            ProviderAccount.id == campaign_data.provider_account_id,
            ProviderAccount.user_id == user_id,
        )
    )

    if not provider_account or not provider_account.is_active:
        raise ValueError("Provider account not found or inactive")

    if provider_account.channel_id != channel.id:
        raise ValueError(
            "Provider account does not belong to the selected channel"
        )

    campaign = Campaign(
        name=campaign_data.name.strip(),
        description=campaign_data.description,
        created_by=user_id,
        contact_list_id=campaign_data.contact_list_id,
        channel_id=campaign_data.channel_id,
        provider_account_id=campaign_data.provider_account_id,
        template_name=campaign_data.template_name,
        template_language=campaign_data.template_language,
        template_components=campaign_data.template_components,
        status="draft",
    )

    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    return campaign


def get_campaign(
    db: Session,
    campaign_id,
    user_id,
) -> Campaign | None:
    query = select(Campaign).where(
        Campaign.id == campaign_id,
        Campaign.created_by == user_id,
    )

    return db.scalar(query)


def get_campaigns(
    db: Session,
    user_id,
    skip: int = 0,
    limit: int = 50,
) -> list[Campaign]:
    query = (
        select(Campaign)
        .where(Campaign.created_by == user_id)
        .order_by(Campaign.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    return list(db.scalars(query).all())




def update_campaign_status(
    db: Session,
    campaign: Campaign,
    new_status: str,
) -> Campaign:
    allowed_transitions = {
        "draft": {"cancelled"},
        "scheduled": {"running", "cancelled"},
        "running": {"completed", "failed"},
        "completed": set(),
        "failed": set(),
        "cancelled": set(),
    }

    current_status = campaign.status

    if new_status not in allowed_transitions.get(current_status, set()):
        raise ValueError(
            f"Invalid campaign status transition: "
            f"{current_status} -> {new_status}"
        )

    campaign.status = new_status

    db.commit()
    db.refresh(campaign)

    return campaign


def schedule_campaign(
    db: Session,
    campaign: Campaign,
    schedule_data: CampaignSchedule,
) -> Campaign:
    if campaign.status != "draft":
        raise ValueError(
            "Only draft campaigns can be scheduled"
        )

    scheduled_at = schedule_data.scheduled_at

    if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
        raise ValueError(
            "Scheduled time must include a timezone"
        )

    if scheduled_at <= datetime.now(timezone.utc):
        raise ValueError(
            "Scheduled time must be in the future"
        )

    campaign.scheduled_at = scheduled_at
    campaign.status = "scheduled"

    db.commit()
    db.refresh(campaign)

    return campaign



