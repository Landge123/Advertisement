
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from uuid import UUID

from sqlalchemy import select, func, update, exists
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine
from app.core.config import settings

from app.models.campaign import Campaign
from app.models.channel import Channel
from app.models.contact import Contact
from app.models.contact_list import ContactList
from app.models.contact_list_member import ContactListMember
from app.models.consent import ConsentRecord
from app.models.suppression import Suppression
from app.models.delivery import Delivery

from app.modules.contacts.service import normalize_phone_number
from app.modules.campaigns.eligibility import (
    get_campaign_recipient_eligibility,
)

from app.integrations.messaging.whatsapp.provider_factory import (
    get_whatsapp_provider,
)

from app.integrations.messaging.whatsapp.msg91.client import MSG91Client
from app.integrations.messaging.whatsapp.msg91.exceptions import (
    MSG91ConnectionError,
    MSG91Error,
    MSG91RateLimitError,
)
from app.integrations.messaging.whatsapp.msg91.schemas import (
    SendTemplateRequest,
)


logger = logging.getLogger(__name__)


def prepare_campaign_deliveries(
    db: Session,
    campaign: Campaign,
) -> int:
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

    logger.info(
        "Prepared campaign deliveries",
        extra={
            "campaign_id": str(campaign.id),
            "created_delivery_count": len(inserted_ids),
        },
    )

    return len(inserted_ids)


def _check_current_eligibility(
    db: Session,
    campaign: Campaign,
    contact_id: UUID,
) -> tuple[bool, str | None]:

    has_membership = exists(
        select(1).where(
            ContactListMember.contact_id == Contact.id,
            ContactListMember.contact_list_id
            == campaign.contact_list_id,
            ContactList.id == ContactListMember.contact_list_id,
            ContactList.id == campaign.contact_list_id,
            ContactList.user_id == campaign.created_by,
        )
    )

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
            has_membership.label("has_membership"),
            has_valid_consent.label("has_valid_consent"),
            is_suppressed.label("is_suppressed"),
        )
        .where(
            Contact.id == contact_id,
            Contact.user_id == campaign.created_by,
        )
    )

    row = db.execute(query).one_or_none()

    if row is None:
        return False, None

    (
        contact,
        membership_exists,
        consent_exists,
        suppression_exists,
    ) = row

    if not membership_exists:
        return False, None

    if not contact.is_active:
        return False, None

    try:
        phone_number = normalize_phone_number(
            contact.phone_number
        )
    except ValueError:
        return False, None

    if phone_number is None:
        return False, None

    if not consent_exists:
        return False, None

    if suppression_exists:
        return False, None

    return True, phone_number

def _build_template_request(
    campaign: Campaign,
    phone_number: str,
) -> SendTemplateRequest:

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
                            "to": [phone_number.lstrip("+")],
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
                (
                    Delivery.next_attempt_at.is_(None)
                    | (Delivery.next_attempt_at <= now)
                ),
            )
            .values(
                status="processing",
                attempt_count=Delivery.attempt_count + 1,
                updated_at=now,
                next_attempt_at=None,
            )
            .returning(
                Delivery.campaign_id,
                Delivery.contact_id,
                Delivery.attempt_count,
            )
        )

        claimed = result.first()
        db.commit()

        if claimed is None:
            return None

        return (
            claimed.campaign_id,
            claimed.contact_id,
            claimed.attempt_count,
        )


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
        "next_attempt_at": None,
    }

    if status == "sent":
        values["sent_at"] = now

        if isinstance(response, dict):
            message_id = (
                response.get("request_id")
                or response.get("message_id")
            )

            if message_id is not None:
                values["provider_message_id"] = str(message_id)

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


def _schedule_delivery_retry(
    delivery_id: UUID,
    attempt_count: int,
    error_message: str,
) -> bool:

    if attempt_count >= settings.DELIVERY_MAX_ATTEMPTS:
        return _set_delivery_result(
            delivery_id,
            "failed",
            error_message=(
                f"Retry limit reached. {error_message}"
            ),
        )

    delay_seconds = min(
        settings.DELIVERY_RETRY_BASE_SECONDS
        * (2 ** (attempt_count - 1)),
        settings.DELIVERY_RETRY_MAX_SECONDS,
    )

    retry_at = datetime.now(timezone.utc) + timedelta(
        seconds=delay_seconds
    )

    with SessionLocal() as db:
        result = db.execute(
            update(Delivery)
            .where(
                Delivery.id == delivery_id,
                Delivery.status == "processing",
            )
            .values(
                status="pending",
                next_attempt_at=retry_at,
                error_message=error_message,
                updated_at=datetime.now(timezone.utc),
            )
        )

        updated = result.rowcount > 0
        db.commit()

    if updated:
        logger.warning(
            "Delivery scheduled for retry",
            extra={
                "delivery_id": str(delivery_id),
                "attempt": attempt_count,
                "retry_delay_seconds": delay_seconds,
            },
        )

    return updated


def process_delivery(delivery_id: UUID) -> str:

    claimed = _claim_delivery(delivery_id)

    if claimed is None:
        return "not_claimed"

    campaign_id, contact_id, attempt_count = claimed

    try:
        with SessionLocal() as db:
            campaign = db.get(Campaign, campaign_id)

            if campaign is None or campaign.status != "running":
                campaign_is_running = False
                is_eligible = False
                phone_number = None
                request = None
                provider_client = None
                
            else:
                campaign_is_running = True

                is_eligible, phone_number = _check_current_eligibility(
                    db,
                    campaign,
                    contact_id,
                )

                request = (
                    _build_template_request(campaign, phone_number)
                    if is_eligible and phone_number is not None
                    else None
                )

                provider_client=(
                    get_whatsapp_provider(
                        db,
                        campaign,
                        msg91_client_factory=MSG91Client,
                    )
                    if request is not None
                    else None
                )

                
    except Exception:
        logger.exception(
            "Delivery preparation failed",
            extra={"delivery_id": str(delivery_id)},
        )

        _set_delivery_result(
            delivery_id,
            "failed",
            error_message="Unable to prepare delivery request.",
        )
        return "failed"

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

    try:
        result = asyncio.run(
        provider_client.send_template(request)
        )

    except MSG91RateLimitError as exc:
        retry_scheduled = _schedule_delivery_retry(
            delivery_id,
            attempt_count,
            str(exc),
        )

        return "retry_scheduled" if retry_scheduled else "unknown"

    except MSG91ConnectionError:
        logger.exception(
            "Provider connection outcome uncertain",
            extra={"delivery_id": str(delivery_id)},
        )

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
        logger.warning(
            "Provider rejected delivery",
            extra={
                "delivery_id": str(delivery_id),
                "attempt": attempt_count,
                "error_type": type(exc).__name__,
            },
        )

        _set_delivery_result(
            delivery_id,
            "failed",
            error_message=str(exc),
        )
        return "failed"

    except Exception:
        logger.exception(
            "Unexpected provider communication error",
            extra={"delivery_id": str(delivery_id)},
        )

        _set_delivery_result(
            delivery_id,
            "unknown",
            error_message=(
                "Unexpected provider communication error. "
                "Provider outcome is uncertain."
            ),
        )
        return "unknown"

    if not isinstance(result, dict) or result.get("status") != "success":
        _set_delivery_result(
            delivery_id,
            "unknown",
            response=result if isinstance(result, dict) else {},
            error_message=(
                "Provider response did not confirm message acceptance."
            ),
        )
        return "unknown"

    updated = _set_delivery_result(
        delivery_id,
        "sent",
        response=result,
    )

    if not updated:
        return "unknown"

    logger.info(
        "Delivery accepted by provider",
        extra={
            "campaign_id": str(campaign_id),
            "delivery_id": str(delivery_id),
            "attempt": attempt_count,
            "provider_message_id": (
                result.get("request_id")
                or result.get("message_id")
            ),
        },
    )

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
        not status_counts.get("sent", 0)
        or status_counts.get("failed", 0)
        or status_counts.get("unknown", 0)
    ):
        campaign.status = "failed"
    else:
        campaign.status = "completed"

    campaign.updated_at = datetime.now(timezone.utc)
    db.commit()

    logger.info(
        "Campaign finalized",
        extra={
            "campaign_id": str(campaign.id),
            "status": campaign.status,
            "delivery_counts": status_counts,
        },
    )

    return campaign.status


def _acquire_campaign_lock(campaign_id: UUID):
    """
    Acquire a PostgreSQL session-level advisory lock.

    The connection must remain open until the campaign execution finishes.
    """

    connection = engine.connect()

    acquired = connection.exec_driver_sql(
        "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))",
        (str(campaign_id),),
    ).scalar()

    if not acquired:
        connection.close()
        return None

    return connection


def run_campaign_delivery(campaign_id: UUID) -> dict:

    lock_connection = _acquire_campaign_lock(campaign_id)

    if lock_connection is None:
        logger.info(
            "Campaign task skipped because another worker holds its lock",
            extra={"campaign_id": str(campaign_id)},
        )

        return {
            "campaign_id": str(campaign_id),
            "status": "already_processing",
        }

    try:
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

            now = datetime.now(timezone.utc)

            delivery_ids = list(
                db.scalars(
                    select(Delivery.id).where(
                        Delivery.campaign_id == campaign_id,
                        Delivery.status == "pending",
                        (
                            Delivery.next_attempt_at.is_(None)
                            | (Delivery.next_attempt_at <= now)
                        ),
                    )
                ).all()
            )

        results = {
            "sent": 0,
            "failed": 0,
            "skipped": 0,
            "unknown": 0,
            "not_claimed": 0,
            "retry_scheduled": 0,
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

    finally:
        try:
            lock_connection.exec_driver_sql(
                "SELECT pg_advisory_unlock(hashtextextended(%s, 0))",
                (str(campaign_id),),
            )
        finally:
            lock_connection.close()


def recover_stale_deliveries() -> dict:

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
                "Delivery exceeded processing timeout. "
                "Provider outcome is uncertain. Manual reconciliation required."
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

        db.commit()

    logger.warning(
        "Stale delivery recovery completed",
        extra={
            "recovered_count": recovered_count,
            "finalized_campaign_count": finalized_campaigns,
        },
    )

    return {
        "status": "completed",
        "recovered_count": recovered_count,
        "finalized_campaign_count": finalized_campaigns,
        "timeout_minutes": timeout_minutes,
    }


def reconcile_running_campaigns() -> dict:
    """
    Requeue running campaigns periodically.

    Advisory locks make this safe when an earlier task is still active.
    This also recovers campaigns whose original Redis enqueue failed.
    """

    with SessionLocal() as db:
        campaign_ids = list(
            db.scalars(
                select(Campaign.id).where(
                    Campaign.status == "running"
                )
            ).all()
        )

    queued_count = 0
    failed_count = 0

    from app.workers.tasks import send_campaign

    for campaign_id in campaign_ids:
        try:
            send_campaign.delay(str(campaign_id))
            queued_count += 1
        except Exception:
            failed_count += 1

            logger.exception(
                "Campaign reconciliation enqueue failed",
                extra={"campaign_id": str(campaign_id)},
            )

    logger.info(
        "Campaign reconciliation completed",
        extra={
            "campaign_count": len(campaign_ids),
            "queued_count": queued_count,
            "failed_count": failed_count,
        },
    )

    return {
        "campaign_count": len(campaign_ids),
        "queued_count": queued_count,
        "failed_count": failed_count,
    }

