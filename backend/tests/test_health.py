import pytest

from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture
def health_client():
    return TestClient(main.app)


def test_liveness_returns_alive(health_client):
    response = health_client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_database_health_success(health_client, monkeypatch):
    monkeypatch.setattr(
        main,
        "_check_database",
        lambda: True,
    )

    response = health_client.get("/health/database")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "connected",
    }


def test_database_health_failure(health_client, monkeypatch):
    monkeypatch.setattr(
        main,
        "_check_database",
        lambda: False,
    )

    response = health_client.get("/health/database")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "database": "disconnected",
    }


def test_redis_health_success(health_client, monkeypatch):
    monkeypatch.setattr(
        main,
        "_check_redis",
        lambda: True,
    )

    response = health_client.get("/health/redis")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "redis": "connected",
    }


def test_redis_health_failure(health_client, monkeypatch):
    monkeypatch.setattr(
        main,
        "_check_redis",
        lambda: False,
    )

    response = health_client.get("/health/redis")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "redis": "disconnected",
    }


def test_readiness_when_all_dependencies_are_healthy(
    health_client,
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "_check_database",
        lambda: True,
    )

    monkeypatch.setattr(
        main,
        "_check_redis",
        lambda: True,
    )

    response = health_client.get("/health/ready")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ready",
        "service": "edureach-backend",
        "checks": {
            "database": "healthy",
            "redis": "healthy",
        },
    }


def test_readiness_fails_when_database_is_unavailable(
    health_client,
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "_check_database",
        lambda: False,
    )

    monkeypatch.setattr(
        main,
        "_check_redis",
        lambda: True,
    )

    response = health_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"]["database"] == "unhealthy"
    assert response.json()["checks"]["redis"] == "healthy"


def test_readiness_fails_when_redis_is_unavailable(
    health_client,
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "_check_database",
        lambda: True,
    )

    monkeypatch.setattr(
        main,
        "_check_redis",
        lambda: False,
    )

    response = health_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"]["database"] == "healthy"
    assert response.json()["checks"]["redis"] == "unhealthy"