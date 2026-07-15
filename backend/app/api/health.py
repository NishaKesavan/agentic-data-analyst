from fastapi import APIRouter

from app.core.config import settings
from app.db import check_database

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    database = check_database()
    status = "healthy" if database.get("ok") else "degraded"
    return {
        "status": status,
        "app": settings.APP_NAME,
        "env": settings.APP_ENV,
        "database": database,
    }
