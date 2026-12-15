from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.catalog import RecordId
from app.api.dependencies import Authenticated, Db
from app.repositories.catalog import list_words
from app.schemas import (
    Exposure,
    HistoryView,
    MagnetQuery,
    MagnetView,
    Page,
    PageQuery,
    ProgressView,
    StartStudy,
    Status,
    StatusChange,
    StudyView,
    WordView,
)
from app.services import study

router = APIRouter()


@router.get("/magnets", tags=["magnets"])
async def magnets(
    query: Annotated[MagnetQuery, Query()], db: Db, auth: Authenticated
) -> Page[WordView]:
    return await list_words(db, auth.user_id, query)


@router.patch("/magnets/{magnet_id}/status", tags=["magnets"])
async def update_status(
    magnet_id: RecordId, payload: StatusChange, db: Db, auth: Authenticated
) -> MagnetView:
    return await study.change_status(db, auth.user_id, magnet_id, Status(payload.status_id))


@router.get("/magnets/{magnet_id}/history", tags=["magnets"])
async def history(
    magnet_id: RecordId, query: Annotated[PageQuery, Query()], db: Db, auth: Authenticated
) -> Page[HistoryView]:
    return await study.history(db, auth.user_id, magnet_id, query)


@router.post("/magnets/{magnet_id}/exposures", tags=["magnets"])
async def exposure(
    magnet_id: RecordId, payload: Exposure, db: Db, auth: Authenticated
) -> MagnetView:
    return await study.record_exposure(db, auth.user_id, magnet_id, payload.event_id)


@router.post("/learning/sessions", status_code=201, tags=["learning"])
async def start(payload: StartStudy, db: Db, auth: Authenticated) -> StudyView:
    return await study.start_study(db, auth.user_id, payload.limit)


@router.get("/learning/sessions/{study_id}/queue", tags=["learning"])
async def queue(
    study_id: UUID, query: Annotated[PageQuery, Query()], db: Db, auth: Authenticated
) -> Page[WordView]:
    return await study.get_queue(db, auth.user_id, study_id, query)


@router.get("/progress", tags=["progress"])
async def progress(db: Db, auth: Authenticated) -> ProgressView:
    return await study.progress(db, auth.user_id)
