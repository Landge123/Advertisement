import os

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"
    ALLOW_PUBLIC_REGISTRATION: bool = False

    DATABASE_URL: str = Field(repr=False, exclude=True, min_length=1)
    REDIS_URL: str = Field(repr=False, exclude=True, min_length=1)

    UPLOAD_DIR: str = "storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = Field(default=20, gt=0)

    MSG91_AUTHKEY: str = Field(default="", repr=False, exclude=True)
    MSG91_INTEGRATED_NUMBER: str = ""
    MSG91_CREDENTIALS_ENCRYPTION_KEY: str = Field(default="", repr=False, exclude=True)

    # Delivery recovery
    DELIVERY_PROCESSING_TIMEOUT_MINUTES: int = 30
    DELIVERY_RECOVERY_INTERVAL_SECONDS: int = 300

    # Safe retry policy
    DELIVERY_MAX_ATTEMPTS: int = 3
    DELIVERY_RETRY_BASE_SECONDS: int = 30
    DELIVERY_RETRY_MAX_SECONDS: int = 300
    DELIVERY_RETRY_INTERVAL_SECONDS: int = 30

    # Campaign dispatch reconciliation
    CAMPAIGN_RECONCILIATION_INTERVAL_SECONDS: int = 60

    # Authentication
    JWT_SECRET_KEY: str = Field(repr=False, exclude=True, min_length=1)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)

    # Login rate limiting
    LOGIN_RATE_LIMIT_ATTEMPTS: int = Field(default=5, gt=0)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=900, gt=0)

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173"

    # Trusted hosts
    TRUSTED_HOSTS: str = ""

    # Database connection pool
    DB_POOL_SIZE: int = Field(default=5, gt=0)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0)
    DB_POOL_TIMEOUT_SECONDS: int = Field(default=30, gt=0)
    DB_POOL_RECYCLE_SECONDS: int = Field(default=1800, gt=0)

    # Celery monitoring
    CELERY_MONITOR_TIMEOUT_SECONDS: int = Field(
        default=2,
        gt=0,
        le=10,
    )

    # Logging
    LOG_LEVEL: str = "INFO"

    @field_validator("DATABASE_URL", "REDIS_URL", "JWT_SECRET_KEY")
    @classmethod
    def require_nonblank_setting(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A nonblank value is required")
        return value

    @field_validator("APP_ENV")
    @classmethod
    def validate_app_env(cls, value: str) -> str:
        value = value.strip().lower()

        if value not in {"development", "testing", "production"}:
            raise ValueError(
                "APP_ENV must be development, testing, or production"
            )

        return value

    @field_validator("JWT_ALGORITHM")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}

        if value not in allowed:
            raise ValueError(
                f"JWT_ALGORITHM must be one of {sorted(allowed)}"
            )

        return value

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.strip().upper()

        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

        if value not in allowed:
            raise ValueError(
                f"LOG_LEVEL must be one of {sorted(allowed)}"
            )

        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [
            item.strip()
            for item in value.split(",")
            if item.strip()
        ]

        if not origins:
            raise ValueError(
                "At least one CORS origin must be configured"
            )

        if "*" in origins:
            raise ValueError(
                "Wildcard CORS origins are not allowed "
                "when credentials are enabled"
            )

        return ",".join(origins)

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    @property
    def trusted_host_list(self) -> list[str]:
        return [
            host.strip()
            for host in self.TRUSTED_HOSTS.split(",")
            if host.strip()
        ]

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.APP_ENV == "production":
            if (
                len(self.JWT_SECRET_KEY.strip()) < 32
                or self.JWT_SECRET_KEY.strip().lower()
                in {
                    "secret",
                    "changeme",
                    "replace-with-a-secure-random-secret",
                }
            ):
                raise ValueError(
                    "Production requires a strong JWT_SECRET_KEY "
                    "of at least 32 characters"
                )

            if not self.trusted_host_list:
                raise ValueError(
                    "TRUSTED_HOSTS must be configured in production"
                )

            if "localhost" not in self.trusted_host_list:
                raise ValueError(
                    "TRUSTED_HOSTS must include localhost "
                    "for the container health check"
                )

            local_origins = {
                "http://localhost",
                "http://localhost:5173",
                "http://127.0.0.1",
                "http://127.0.0.1:5173",
            }

            if any(
                origin.lower() in local_origins
                for origin in self.cors_origin_list
            ):
                raise ValueError(
                    "Local development CORS origins are not "
                    "allowed in production"
                )

        return self

    model_config = SettingsConfigDict(
        env_file=None if os.getenv("APP_ENV") == "testing" else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()
