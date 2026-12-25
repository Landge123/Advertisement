
import logging
from uuid import UUID

from app.workers.celery_app import celery_app

from app.modules.campaigns.delivery_service import (
    run_campaign_delivery,
    recover_stale_deliveries,
    reconcile_running_campaigns,
)


logger = logging.getLogger(__name__)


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
    return run_campaign_delivery(UUID(campaign_id))


@celery_app.task(
    name="app.workers.tasks.recover_stale_deliveries",
    max_retries=0,
)
def recover_stale_deliveries_task():
    return recover_stale_deliveries()


@celery_app.task(
    name="app.workers.tasks.reconcile_running_campaigns",
    max_retries=0,
)
def reconcile_running_campaigns_task():
    return reconcile_running_campaigns()
