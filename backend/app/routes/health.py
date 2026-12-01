import logging

from fastapi import APIRouter, HTTPException
from pymongo.errors import PyMongoError

from app.database import database

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    try:
        database.command("ping")
    except PyMongoError as exc:
        logger.error("MongoDB health check failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc

    return {"status": "ok", "database": "connected", "application": "SupportOps"}
