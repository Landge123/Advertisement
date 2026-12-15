from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.core.database import engine
from app.api.v1.auth import router as auth_router
from app.api.v1.contacts import router as contacts_router
from app.api.v1.campaigns import router as campaigns_router
from app.api.v1.contact_lists import router as contact_lists_router
from app.api.v1.consent import router as consent_router
from app.api.v1.suppression import router as suppression_router


app = FastAPI(
    title="EduReach API",
    description="Multi-Channel Marketing Platform API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router,prefix="/api/v1",)

app.include_router(contacts_router, prefix="/api/v1")

app.include_router(campaigns_router, prefix="/api/v1")

app.include_router(contact_lists_router, prefix="/api/v1")

app.include_router(consent_router, prefix="/api/v1")

app.include_router(suppression_router, prefix="/api/v1")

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
    return {
        "status": "healthy",
        "service": "edureach-backend",
    }

@app.get("/health/database")
async def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected",
        }

