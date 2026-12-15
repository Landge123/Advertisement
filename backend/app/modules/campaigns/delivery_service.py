import asyncio
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy import update

from app.core.database import SessionLocal
from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.contact_list_member import ContactListMember
from app.models.consent import ConsentRecord
from app.models.suppression import Suppression
from app.models.delivery import Delivery
from datetime import datetime, timezone, timedelta
from app.core.config import settings


from app.modules.contacts.service import normalize_phone_number
from app.modules.campaigns.eligibility import (
    get_campaign_recipient_eligibility,
)

from app.integrations.messaging.whatsapp.msg91.client import MSG91Client
from app.integrations.messaging.whatsapp.msg91.exceptions import (
    MSG91ConnectionError,
    MSG91Error,
)
from app.integrations.messaging.whatsapp.msg91.schemas import (
    SendTemplateRequest,
)


def prepare_campaign_deliveries(
    db: Session,
    campaign: Campaign,
) -> int:
    """
    Create one pending delivery for each eligible recipient.
    Duplicate campaign/contact deliveries are ignored.
    """

    eligibility = get_campaign_recipient_eligibility(db, campaign)
    recipients = eligibility["eligible"]

    if not recipients:
        return 0

    values = [
        {
            "campaign_id": campaign.id,
            "contact_id": UUID(recipient["contact_id"]),
            "status": "pending",
            "attempt_count": 0,
            "provider_response": {},
        }
        for recipient in recipients
    ]

    statement = (
        insert(Delivery)
        .values(values)
        .on_conflict_do_nothing(
            constraint="uq_deliveries_campaign_contact"
        )
        .returning(Delivery.id)
    )

    inserted_ids = db.scalars(statement).all()
    db.commit()

    return len(inserted_ids)


def _check_current_eligibility(
    db: Session,
    campaign: Campaign,
    contact_id: UUID,
) -> tuple[bool, str | None]:
    """
    Revalidate the recipient immediately before sending.
    """

    contact = db.scalar(
        select(Contact).where(Contact.id == contact_id)
    )

    if contact is None:
        return False, None

    membership_exists = db.scalar(
        select(ContactListMember.id).where(
            ContactListMember.contact_id == contact_id,
            ContactListMember.contact_list_id == campaign.contact_list_id,
        )
    )

    if membership_exists is None:
        return False, None

    if not contact.is_active:
        return False, None

    try:
        phone_number = normalize_phone_number(contact.phone_number)
    except ValueError:
        return False, None

    if phone_number is None:
        return False, None

    consent_exists = db.scalar(
        select(ConsentRecord.id).where(
            ConsentRecord.contact_id == contact_id,
            ConsentRecord.channel_id == campaign.channel_id,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
    )

    if consent_exists is None:
        return False, None

    suppression_exists = db.scalar(
        select(Suppression.id).where(
            Suppression.contact_id == contact_id,
            Suppression.channel_id == campaign.channel_id,
        )
    )

    if suppression_exists is not None:
        return False, None

    return True, phone_number



def _build_template_request(
    campaign: Campaign,
    phone_number: str,
) -> SendTemplateRequest:
    """
    Build an MSG91 template request.

    The phone normalizer returns international numbers with a
    leading '+'. MSG91 schema requires digits only.
    """

    msg91_phone_number = phone_number.lstrip("+")

    return SendTemplateRequest.model_validate(
        {
            "content_type": "template",
            "payload": {
                "type": "template",
                "template": {
                    "name": campaign.template_name,
                    "language": {
                        "code": campaign.template_language,
                        "policy": "deterministic",
                    },
                    "to_and_components": [
                        {
                            "to": [msg91_phone_number],
                            "components": campaign.template_components or {},
                        }
                    ],
                },
            },
        }
    )



def _claim_delivery(delivery_id):
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        result = db.execute(
            update(Delivery)
            .where(
                Delivery.id == delivery_id,
                Delivery.status == "pending",
            )
            .values(
                status="processing",
                attempt_count=Delivery.attempt_count + 1,
                updated_at=now,
            )
            .returning(
                Delivery.campaign_id,
                Delivery.contact_id,
            )
        )

        claimed = result.first()
        db.commit()

        if claimed is None:
            return None

        return claimed.campaign_id, claimed.contact_id

def _set_delivery_result(
    delivery_id,
    status,
    response=None,
    error_message=None,
):
    now = datetime.now(timezone.utc)

    values = {
        "status": status,
        "provider_response": response or {},
        "error_message": error_message,
        "updated_at": now,
    }

    if status == "sent":
        values["sent_at"] = now

        if isinstance(response, dict):
            values["provider_message_id"] = (
                response.get("request_id")
                or response.get("message_id")
            )

    with SessionLocal() as db:
        result = db.execute(
            update(Delivery)
            .where(
                Delivery.id == delivery_id,
                Delivery.status == "processing",
            )
            .values(**values)
        )

        updated = result.rowcount > 0
        db.commit()

        return updated


def process_delivery(delivery_id: UUID) -> str:
    """
    Process one delivery safely.

    Status flow:
        pending -> processing -> sent / failed / skipped / unknown

    Provider outcomes that cannot be confirmed are marked unknown.
    Unknown deliveries are never automatically resent.
    """

    claimed = _claim_delivery(delivery_id)

    if claimed is None:
        return "not_claimed"

    campaign_id, contact_id = claimed

    # Step 1: Load campaign, recheck eligibility and build request.
    # Errors here happen before contacting the provider.
    try:
        with SessionLocal() as db:
            campaign = db.get(Campaign, campaign_id)

            if campaign is None or campaign.status != "running":
                campaign_is_running = False
                is_eligible = False
                phone_number = None
                request = None

            else:
                campaign_is_running = True

                is_eligible, phone_number = _check_current_eligibility(
                    db,
                    campaign,
                    contact_id,
                )

                if is_eligible and phone_number is not None:
                    request = _build_template_request(
                        campaign,
                        phone_number,
                    )
                else:
                    request = None

    except Exception as exc:
        _set_delivery_result(
            delivery_id,
            "failed",
            error_message=(
                f"Unable to prepare delivery request: {str(exc)}"
            ),
        )
        return "failed"

    # Step 2: Handle campaign and recipient eligibility.
    if not campaign_is_running:
        _set_delivery_result(
            delivery_id,
            "skipped",
            error_message="Campaign is no longer running.",
        )
        return "skipped"

    if not is_eligible or phone_number is None:
        _set_delivery_result(
            delivery_id,
            "skipped",
            error_message="Recipient is no longer eligible.",
        )
        return "skipped"

    # Step 3: Send the message.
    try:
        result = asyncio.run(
            MSG91Client().send_template(request)
        )

    except MSG91ConnectionError:
        _set_delivery_result(
            delivery_id,
            "unknown",
            error_message=(
                "Provider connection outcome is uncertain. "
                "Manual reconciliation is required."
            ),
        )
        return "unknown"

    except MSG91Error as exc:
        _set_delivery_result(
            delivery_id,
            "failed",
            error_message=str(exc),
        )
        return "failed"

    except Exception as exc:
        _set_delivery_result(
            delivery_id,
            "unknown",
            error_message=(
                "Unexpected error during provider communication. "
                "Provider outcome is uncertain. "
                f"Details: {str(exc)}"
            ),
        )
        return "unknown"

    # Step 4: Persist successful provider response.
    # Message ID is extracted inside _set_delivery_result().
    updated = _set_delivery_result(
        delivery_id,
        "sent",
        response=result,
    )

    # Recovery may have marked this delivery unknown while the
    # provider request was in progress. Never overwrite that state.
    if not updated:
        return "unknown"

    return "sent"

def finalize_campaign(
    db: Session,
    campaign: Campaign,
) -> str:
    counts = db.execute(
        select(
            Delivery.status,
            func.count(Delivery.id),
        )
        .where(Delivery.campaign_id == campaign.id)
        .group_by(Delivery.status)
    ).all()

    status_counts = {
        status_value: count
        for status_value, count in counts
    }

    if (
        status_counts.get("pending", 0)
        or status_counts.get("processing", 0)
    ):
        return "running"

    if (
        status_counts.get("failed", 0)
        or status_counts.get("unknown", 0)
    ):
        campaign.status = "failed"
    else:
        campaign.status = "completed"

    campaign.updated_at = datetime.now(timezone.utc)
    db.commit()

    return campaign.status


def run_campaign_delivery(campaign_id: UUID) -> dict:
    """
    Prepare and process all pending deliveries for a running campaign.
    """

    with SessionLocal() as db:
        campaign = db.get(Campaign, campaign_id)

        if campaign is None:
            return {
                "status": "not_found",
                "campaign_id": str(campaign_id),
            }

        if campaign.status != "running":
            return {
                "status": "not_running",
                "campaign_id": str(campaign_id),
            }

        prepare_campaign_deliveries(db, campaign)

        delivery_ids = list(
            db.scalars(
                select(Delivery.id).where(
                    Delivery.campaign_id == campaign_id,
                    Delivery.status == "pending",
                )
            ).all()
        )

    results = {
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "unknown": 0,
        "not_claimed": 0,
    }

    for delivery_id in delivery_ids:
        result = process_delivery(delivery_id)
        results[result] = results.get(result, 0) + 1

    with SessionLocal() as db:
        campaign = db.get(Campaign, campaign_id)

        if campaign is not None and campaign.status == "running":
            final_status = finalize_campaign(db, campaign)
        else:
            final_status = "not_running"

    return {
        "campaign_id": str(campaign_id),
        "status": final_status,
        "results": results,
    }


def recover_stale_deliveries() -> dict:
    """
    Find deliveries stuck in processing beyond the configured timeout.

    Stale deliveries are marked unknown, never pending, because the
    provider may already have accepted the original message.

    A row lock prevents two recovery workers from processing the
    same delivery simultaneously.
    """

    timeout_minutes = settings.DELIVERY_PROCESSING_TIMEOUT_MINUTES

    if timeout_minutes <= 0:
        raise ValueError(
            "DELIVERY_PROCESSING_TIMEOUT_MINUTES must be greater than zero."
        )

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=timeout_minutes)

    recovered_count = 0
    affected_campaign_ids = set()

    with SessionLocal() as db:
        stale_deliveries = db.scalars(
            select(Delivery)
            .where(
                Delivery.status == "processing",
                Delivery.updated_at < cutoff,
            )
            .with_for_update(skip_locked=True)
        ).all()

        for delivery in stale_deliveries:
            delivery.status = "unknown"
            delivery.error_message = (
                "Delivery remained in processing beyond the configured "
                "timeout. Provider outcome is uncertain. Manual "
                "reconciliation is required; automatic resend is disabled."
            )
            delivery.updated_at = now

            affected_campaign_ids.add(delivery.campaign_id)
            recovered_count += 1

        db.flush()

        finalized_campaigns = 0

        for campaign_id in affected_campaign_ids:
            campaign = db.get(Campaign, campaign_id)

            if campaign is not None and campaign.status == "running":
                finalize_campaign(db, campaign)
                finalized_campaigns += 1

        # Persist recovery even when there were no affected campaigns.
        db.commit()

    return {
        "status": "completed",
        "recovered_count": recovered_count,
        "finalized_campaign_count": finalized_campaigns,
        "timeout_minutes": timeout_minutes,
    }
