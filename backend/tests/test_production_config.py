
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "APP_ENV": "production",
        "DATABASE_URL": (
            "postgresql+psycopg://user:password@localhost/test"
        ),
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET_KEY": "a" * 64,
        "CORS_ORIGINS": "https://app.example.com",
        "TRUSTED_HOSTS": "api.example.com,localhost",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_settings_accept_valid_configuration():
    settings = make_settings()

    assert settings.APP_ENV == "production"
    assert settings.LOG_LEVEL == "INFO"
    assert "localhost" in settings.trusted_host_list


def test_production_rejects_short_jwt_secret():
    with pytest.raises(ValidationError):
        make_settings(JWT_SECRET_KEY="short")


def test_production_requires_trusted_hosts():
    with pytest.raises(ValidationError):
        make_settings(TRUSTED_HOSTS="")


def test_production_requires_localhost_for_health_check():
    with pytest.raises(ValidationError):
        make_settings(TRUSTED_HOSTS="api.example.com")


def test_production_rejects_local_cors_origin():
    with pytest.raises(ValidationError):
        make_settings(
            CORS_ORIGINS="http://localhost:5173"
        )


def test_development_allows_local_configuration():
    settings = Settings(
        APP_ENV="development",
        DATABASE_URL="postgresql+psycopg://user:password@localhost/test",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET_KEY="development-secret",
    )

    assert settings.APP_ENV == "development"
