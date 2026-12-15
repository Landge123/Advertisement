
from uuid import UUID

from app.workers.celery_app import celery_app

from app.modules.campaigns.delivery_service import (
    run_campaign_delivery,
    recover_stale_deliveries,
)


@celery_app.task(name="app.workers.tasks.health_check")
def health_check():
    return {
        "status": "ok",
        "message": "Celery worker is working",
    }


@celery_app.task(
    name="app.workers.tasks.send_campaign",
    bind=True,
    max_retries=0,
)
def send_campaign(self, campaign_id: str):
    """
    Execute a campaign's pending deliveries.

    Automatic retries remain disabled because provider timeouts can
    leave actual message delivery outcomes uncertain.
    """

    return run_campaign_delivery(UUID(campaign_id))


@celery_app.task(
    name="app.workers.tasks.recover_stale_deliveries",
    max_retries=0,
)
def recover_stale_deliveries_task():
    """
    Mark deliveries stuck in processing as unknown.

    This task does not resend messages.
    """

    return recover_stale_deliveries()
