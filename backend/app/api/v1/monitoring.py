from datetime import datetime, timezone

from celery import current_app
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.campaign import Campaign
from app.models.delivery import Delivery
from app.workers.celery_app import celery_app


router = APIRouter(
    prefix="/monitoring",
    tags=["Monitoring"],
)


def _get_worker_status() -> dict:
    """
    Inspect Celery workers and report their task activity.

    Worker inspection failures are reported as offline rather
    than causing the monitoring endpoint to crash.
    """
    try:
        inspector = celery_app.control.inspect(
            timeout=settings.CELERY_MONITOR_TIMEOUT_SECONDS
        )

        ping_results = inspector.ping()

        if not ping_results:
            return {
                "status": "offline",
                "online_workers": 0,
                "workers": {},
            }

        active_results = inspector.active() or {}
        reserved_results = inspector.reserved() or {}
        scheduled_results = inspector.scheduled() or {}

        workers = {}

        for worker_name in ping_results:
            active_tasks = active_results.get(worker_name) or []
            reserved_tasks = reserved_results.get(worker_name) or []
            scheduled_tasks = scheduled_results.get(worker_name) or []

            workers[worker_name] = {
                "status": "online",
                "active_tasks": len(active_tasks),
                "reserved_tasks": len(reserved_tasks),
                "scheduled_tasks": len(scheduled_tasks),
                "total_tasks": (
                    len(active_tasks)
                    + len(reserved_tasks)
                    + len(scheduled_tasks)
                ),
            }

        return {
            "status": "online",
            "online_workers": len(workers),
            "workers": workers,
        }

    except Exception:
        return {
            "status": "offline",
            "online_workers": 0,
            "workers": {},
        }


def _get_status_counts(db: Session, model) -> dict:
    """
    Return a status-to-count dictionary for a model.
    """
    rows = db.execute(
        select(
            model.status,
            func.count(model.id),
        ).group_by(model.status)
    ).all()

    counts = {
        status_value: count
        for status_value, count in rows
    }

    return {
        "total": sum(counts.values()),
        "by_status": counts,
    }


@router.get(
    "/overview",
    summary="Operational monitoring overview",
)
def monitoring_overview(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Return worker, delivery, and campaign monitoring information.

    Requires an authenticated user.
    """
    try:
        delivery_metrics = _get_status_counts(db, Delivery)
        campaign_metrics = _get_status_counts(db, Campaign)

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve monitoring metrics.",
        )

    worker_metrics = _get_worker_status()

    overall_status = (
        "healthy"
        if worker_metrics["status"] == "online"
        else "degraded"
    )

    return {
        "status": overall_status,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "workers": worker_metrics,
        "deliveries": delivery_metrics,
        "campaigns": campaign_metrics,
    }