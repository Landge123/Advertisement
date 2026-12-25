import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy import text

from app.api.v1.channels import router as channels_router
from app.api.v1.provider_accounts import router as provider_accounts_router

from app.core.config import settings
from app.core.database import engine
from app.core.rate_limit import get_redis_client

from app.api.v1.auth import router as auth_router
from app.api.v1.contacts import router as contacts_router
from app.api.v1.campaigns import router as campaigns_router
from app.api.v1.contact_lists import router as contact_lists_router
from app.api.v1.consent import router as consent_router
from app.api.v1.suppression import router as suppression_router
from app.api.v1.monitoring import router as monitoring_router

from app.api.v1.deliveries import router as deliveries_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.imports import router as imports_router


app = FastAPI(
    title="EduReach API",
    description="Multi-Channel Marketing Platform API",
    version="0.1.0",
)


if settings.trusted_host_list:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.trusted_host_list,
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


app.include_router(auth_router, prefix="/api/v1")
app.include_router(contacts_router, prefix="/api/v1")
app.include_router(campaigns_router, prefix="/api/v1")
app.include_router(contact_lists_router, prefix="/api/v1")
app.include_router(consent_router, prefix="/api/v1")
app.include_router(suppression_router, prefix="/api/v1")
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(channels_router, prefix="/api/v1")
app.include_router(provider_accounts_router, prefix="/api/v1")
app.include_router(deliveries_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(imports_router, prefix="/api/v1")

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format=(
        "%(asctime)s %(levelname)s "
        "%(name)s %(message)s"
    ),
)

logger = logging.getLogger("edureach")



def _check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    except Exception:
        return False


def _check_redis() -> bool:
    try:
        return bool(get_redis_client().ping())

    except Exception:
        return False


@app.get("/")
async def root():
    return {
        "application": "EduReach",
        "message": "Multi-Channel Marketing Platform API",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
async def health_check():
    """
    Liveness check.

    Indicates that the API process is running.
    Does not depend on external services.
    """
    return {
        "status": "alive",
        "service": "edureach-backend",
    }


@app.get("/health/database")
async def database_health():
    healthy = _check_database()

    payload = {
        "status": "healthy" if healthy else "unhealthy",
        "database": "connected" if healthy else "disconnected",
    }

    return JSONResponse(
        status_code=200 if healthy else 503,
        content=payload,
    )


@app.get("/health/redis")
async def redis_health():
    healthy = _check_redis()

    payload = {
        "status": "healthy" if healthy else "unhealthy",
        "redis": "connected" if healthy else "disconnected",
    }

    return JSONResponse(
        status_code=200 if healthy else 503,
        content=payload,
    )


@app.get("/health/ready")
async def readiness_check():
    """
    Readiness check.

    The application is ready only when PostgreSQL and Redis
    are both reachable.
    """
    database_healthy = _check_database()
    redis_healthy = _check_redis()

    ready = database_healthy and redis_healthy

    payload = {
        "status": "ready" if ready else "not_ready",
        "service": "edureach-backend",
        "checks": {
            "database": (
                "healthy" if database_healthy else "unhealthy"
            ),
            "redis": (
                "healthy" if redis_healthy else "unhealthy"
            ),
        },
    }

    return JSONResponse(
        status_code=200 if ready else 503,
        content=payload,
    )
