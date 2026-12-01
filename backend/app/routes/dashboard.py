import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.routes.auth import require_agent
from app.services.dashboard import DashboardDataUnavailable, load_dashboard_data

router = APIRouter(dependencies=[Depends(require_agent)])
logger = logging.getLogger(__name__)


@router.get("/dashboard", tags=["dashboard"])
def get_dashboard() -> dict[str, Any]:
    try:
        return load_dashboard_data()
    except DashboardDataUnavailable as exc:
        logger.error("Dashboard data is unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.error("Dashboard data is invalid: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Dashboard data contains an invalid ticket timestamp.",
        ) from exc
