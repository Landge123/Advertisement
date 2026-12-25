from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.core.dependencies import get_current_user
import app.api.v1.monitoring as monitoring


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, results=None, should_fail=False):
        self.results = list(results or [])
        self.should_fail = should_fail

    def execute(self, statement):
        if self.should_fail:
            raise RuntimeError("Database unavailable")

        if not self.results:
            return FakeResult([])

        return FakeResult(self.results.pop(0))

    def rollback(self):
        pass


@pytest.fixture
def monitoring_client():
    db = FakeDB(
        results=[
            [
                ("sent", 20),
                ("pending", 5),
                ("failed", 2),
                ("unknown", 1),
            ],
            [
                ("completed", 3),
                ("running", 1),
                ("draft", 2),
            ],
        ]
    )

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = (
        lambda: SimpleNamespace(id=uuid4())
    )

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def test_monitoring_requires_authentication(monkeypatch):
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)

    with TestClient(app) as client:
        response = client.get("/api/v1/monitoring/overview")

    assert response.status_code == 401


def test_monitoring_overview_success(
    monitoring_client,
    monkeypatch,
):
    monkeypatch.setattr(
        monitoring,
        "_get_worker_status",
        lambda: {
            "status": "online",
            "online_workers": 1,
            "workers": {
                "celery@worker1": {
                    "status": "online",
                    "active_tasks": 2,
                    "reserved_tasks": 1,
                    "scheduled_tasks": 0,
                    "total_tasks": 3,
                }
            },
        },
    )

    response = monitoring_client.get(
        "/api/v1/monitoring/overview"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"

    assert data["workers"]["online_workers"] == 1

    assert data["deliveries"]["total"] == 28
    assert data["deliveries"]["by_status"]["sent"] == 20
    assert data["deliveries"]["by_status"]["pending"] == 5
    assert data["deliveries"]["by_status"]["failed"] == 2
    assert data["deliveries"]["by_status"]["unknown"] == 1

    assert data["campaigns"]["total"] == 6
    assert data["campaigns"]["by_status"]["completed"] == 3
    assert data["campaigns"]["by_status"]["running"] == 1
    assert data["campaigns"]["by_status"]["draft"] == 2


def test_monitoring_reports_degraded_when_workers_are_offline(
    monitoring_client,
    monkeypatch,
):
    monkeypatch.setattr(
        monitoring,
        "_get_worker_status",
        lambda: {
            "status": "offline",
            "online_workers": 0,
            "workers": {},
        },
    )

    response = monitoring_client.get(
        "/api/v1/monitoring/overview"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["workers"]["online_workers"] == 0


def test_worker_status_returns_offline_on_inspection_error(
    monkeypatch,
):
    class BrokenControl:
        def inspect(self, timeout):
            raise RuntimeError("Redis unavailable")

    monkeypatch.setattr(
        monitoring.celery_app,
        "control",
        BrokenControl(),
    )

    result = monitoring._get_worker_status()

    assert result == {
        "status": "offline",
        "online_workers": 0,
        "workers": {},
    }


def test_worker_status_counts_tasks(monkeypatch):
    class FakeInspector:
        def ping(self):
            return {"worker1": {"ok": "pong"}}

        def active(self):
            return {
                "worker1": [{"id": "1"}, {"id": "2"}]
            }

        def reserved(self):
            return {
                "worker1": [{"id": "3"}]
            }

        def scheduled(self):
            return {
                "worker1": []
            }

    class FakeControl:
        def inspect(self, timeout):
            return FakeInspector()

    monkeypatch.setattr(
        monitoring.celery_app,
        "control",
        FakeControl(),
    )

    result = monitoring._get_worker_status()

    assert result["status"] == "online"
    assert result["online_workers"] == 1
    assert result["workers"]["worker1"]["active_tasks"] == 2
    assert result["workers"]["worker1"]["reserved_tasks"] == 1
    assert result["workers"]["worker1"]["scheduled_tasks"] == 0
    assert result["workers"]["worker1"]["total_tasks"] == 3


def test_monitoring_returns_503_when_database_fails():
    db = FakeDB(should_fail=True)

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = (
        lambda: SimpleNamespace(id=uuid4())
    )

    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/monitoring/overview"
            )

        assert response.status_code == 503

    finally:
        app.dependency_overrides.clear()