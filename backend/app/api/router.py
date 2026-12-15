import logging

from anyio import fail_after
from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api import auth, catalog, study
from app.api.dependencies import Db
from app.core.errors import AppError
from app.models import AuthSession, MagnetHistoryStatus
from app.schemas import HealthView, Status

logger = logging.getLogger(__name__)
router = APIRouter()
router.include_router(auth.router)
router.include_router(catalog.router)
router.include_router(study.router)


@router.get("/health/live", tags=["health"])
async def health_live() -> HealthView:
    return HealthView()


@router.get("/health/ready", tags=["health"])
async def health_ready(db: Db) -> HealthView:
    try:
        with fail_after(3):
            # Selecting from the sessions table also detects a still-unmigrated Flask database.
            session_probe = select(AuthSession.token_hash).limit(1).scalar_subquery()
            status_id = await db.scalar(
                select(MagnetHistoryStatus.id, session_probe).where(
                    MagnetHistoryStatus.id == Status.INITIAL
                )
            )
    except (SQLAlchemyError, OSError, TimeoutError) as error:
        logger.warning("database_not_ready", extra={"error_type": type(error).__name__})
        raise AppError(503, "not_ready", "The database is not ready.") from None
    if status_id is None:
        raise AppError(503, "not_ready", "The database is not ready.")
    return HealthView()
