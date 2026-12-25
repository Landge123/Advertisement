
from celery import Celery

from app.core.config import settings


celery_app = Celery(
    "advertising_camp",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,

    beat_schedule={
        # Preserve the existing schedule key for compatibility.
        "recover-stale-deliveries-every-5-minutes": {
            "task": "app.workers.tasks.recover_stale_deliveries",
            "schedule": settings.DELIVERY_RECOVERY_INTERVAL_SECONDS,
        },
        "reconcile-running-campaigns": {
            "task": "app.workers.tasks.reconcile_running_campaigns",
            "schedule": settings.CAMPAIGN_RECONCILIATION_INTERVAL_SECONDS,
        },
    },
)
