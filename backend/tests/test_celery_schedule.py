
from app.core.config import settings
from app.workers.celery_app import celery_app


def test_stale_delivery_recovery_is_scheduled():
    schedule = celery_app.conf.beat_schedule

    task_entry = schedule[
        "recover-stale-deliveries-every-5-minutes"
    ]

    assert (
        task_entry["task"]
        == "app.workers.tasks.recover_stale_deliveries"
    )

    assert (
        task_entry["schedule"]
        == settings.DELIVERY_RECOVERY_INTERVAL_SECONDS
    )


def test_delivery_recovery_interval_is_positive():
    assert settings.DELIVERY_RECOVERY_INTERVAL_SECONDS > 0
