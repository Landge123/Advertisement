
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"
    ALLOW_PUBLIC_REGISTRATION: bool = False

    DATABASE_URL: str
    REDIS_URL: str

    UPLOAD_DIR: str = "storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = 20

    MSG91_AUTHKEY: str = ""
    MSG91_INTEGRATED_NUMBER: str = ""

    # Delivery recovery
    DELIVERY_PROCESSING_TIMEOUT_MINUTES: int = 30
    DELIVERY_RECOVERY_INTERVAL_SECONDS: int = 300

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
