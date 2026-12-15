from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, exists, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.learning.ordering import Candidate, weighted_order
from app.models import ExposureEvent, Magnet, MagnetHistory, StudySession, User, Word
from app.repositories.catalog import current_status, list_units, magnet_view, queue_words, word_view
from app.schemas import (
    HistoryView,
    MagnetView,
    Page,
    PageQuery,
    ProgressView,
    RecentView,
    Status,
    StatusTotals,
    StudyView,
    UnitView,
    WordView,
)

MAX_CANDIDATES = 10000
COUNTER_MAX = 2**63 - 1


async def set_unit_selection(
    db: AsyncSession, user_id: int, book_id: int, unit_id: int, selected: bool
) -> UnitView:
    word_ids = select(Word.id).where(Word.book_id == book_id, Word.unit_id == unit_id)
    if not await db.scalar(select(exists(word_ids))):
        raise AppError(404, "unit_not_found", "Unit not found.")
    # Serialize selection against other selection requests for the same learner.
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    owned = (Magnet.user_id == user_id, Magnet.word_id.in_(word_ids))
    if selected:
        await db.execute(
            insert(Magnet)
            .from_select(
                [Magnet.word_id, Magnet.user_id],
                select(Word.id, literal(user_id)).where(Word.id.in_(word_ids)),
            )
            .on_conflict_do_nothing(index_elements=[Magnet.user_id, Magnet.word_id])
        )
    await db.execute(
        update(Magnet).where(*owned, Magnet.selected.is_not(selected)).values(selected=selected)
    )
    if selected:
        await db.execute(
            insert(MagnetHistory).from_select(
                [MagnetHistory.magnet_id, MagnetHistory.status_id],
                select(Magnet.id, literal(int(Status.INITIAL))).where(
                    *owned,
                    ~exists(select(MagnetHistory.id).where(MagnetHistory.magnet_id == Magnet.id)),
                ),
            )
        )
    unit = (await list_units(db, user_id, book_id, unit_id))[0]
    await db.commit()
    return unit


async def owned_magnet(
    db: AsyncSession, user_id: int, magnet_id: int, *, lock: bool = False
) -> Magnet:
    statement = select(Magnet).where(Magnet.id == magnet_id, Magnet.user_id == user_id)
    if lock:
        statement = statement.with_for_update()
    magnet = await db.scalar(statement)
    if magnet is None:
        raise AppError(404, "magnet_not_found", "Magnet not found.")
    return magnet


async def _latest(db: AsyncSession, magnet_id: int) -> int | None:
    return (
        await db.execute(
            select(MagnetHistory.status_id)
            .where(MagnetHistory.magnet_id == magnet_id)
            .order_by(MagnetHistory.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def change_status(
    db: AsyncSession, user_id: int, magnet_id: int, status: Status
) -> MagnetView:
    magnet = await owned_magnet(db, user_id, magnet_id, lock=True)
    if not magnet.selected:
        raise AppError(409, "magnet_inactive", "Select the unit before studying this Magnet.")
    if await _latest(db, magnet.id) != status:
        db.add(MagnetHistory(magnet_id=magnet.id, status_id=status))
    view = magnet_view(magnet, status)
    await db.commit()
    return view


async def record_exposure(
    db: AsyncSession, user_id: int, magnet_id: int, event_id: UUID
) -> MagnetView:
    magnet = await owned_magnet(db, user_id, magnet_id, lock=True)
    if not magnet.selected:
        raise AppError(409, "magnet_inactive", "Select the unit before studying this Magnet.")
    inserted = await db.scalar(
        insert(ExposureEvent)
        .values(magnet_id=magnet_id, event_id=event_id)
        .on_conflict_do_nothing(index_elements=[ExposureEvent.magnet_id, ExposureEvent.event_id])
        .returning(ExposureEvent.event_id)
    )
    if inserted is not None and magnet.fetch < COUNTER_MAX:
        magnet.fetch += 1
    view = magnet_view(magnet, await _latest(db, magnet.id))
    await db.commit()
    return view


async def history(
    db: AsyncSession, user_id: int, magnet_id: int, query: PageQuery
) -> Page[HistoryView]:
    await owned_magnet(db, user_id, magnet_id)
    filtered = select(MagnetHistory).where(MagnetHistory.magnet_id == magnet_id)
    total = await db.scalar(
        select(func.count()).select_from(filtered.with_only_columns(MagnetHistory.id).subquery())
    )
    records = await db.scalars(
        filtered.order_by(MagnetHistory.id.desc()).offset(query.offset).limit(query.size)
    )
    return Page(
        items=[HistoryView.model_validate(record) for record in records],
        total=total or 0,
        page=query.page,
        size=query.size,
    )


async def start_study(db: AsyncSession, user_id: int, limit: int) -> StudyView:
    candidates = (
        await db.execute(
            select(Magnet.id, current_status().scalar_subquery(), Magnet.fetch)
            .where(Magnet.user_id == user_id, Magnet.selected.is_(True))
            .order_by(Magnet.id)
            .limit(MAX_CANDIDATES + 1)
        )
    ).all()
    if len(candidates) > MAX_CANDIDATES:
        raise AppError(
            409, "study_scope_large", "Deselect some units before starting a study session."
        )
    ordered = weighted_order(
        Candidate(magnet_id, Status(status_id or Status.INITIAL), count)
        for magnet_id, status_id, count in candidates
    )[:limit]
    now = datetime.now(UTC)
    record = StudySession(
        id=uuid4(), user_id=user_id, magnet_ids=ordered, expires_at=now + timedelta(hours=24)
    )
    db.add(record)
    await db.commit()
    return StudyView(id=record.id, total=len(ordered))


async def get_queue(
    db: AsyncSession, user_id: int, study_id: UUID, query: PageQuery
) -> Page[WordView]:
    record = await db.scalar(
        select(StudySession).where(
            StudySession.id == study_id,
            StudySession.user_id == user_id,
            StudySession.expires_at > datetime.now(UTC),
        )
    )
    if record is None:
        raise AppError(404, "study_not_found", "Study session not found or expired.")
    words, total = await queue_words(db, user_id, record.magnet_ids, query.offset, query.size)
    return Page(items=words, total=total, page=query.page, size=query.size)


async def progress(db: AsyncSession, user_id: int) -> ProgressView:
    status = current_status().scalar_subquery()
    grouped = await db.execute(
        select(status, func.count())
        .where(Magnet.user_id == user_id, Magnet.selected.is_(True))
        .group_by(status)
    )
    counts = {
        Status(status_id or Status.INITIAL).name.lower(): number for status_id, number in grouped
    }
    owned_history = (
        select(MagnetHistory)
        .join(Magnet, Magnet.id == MagnetHistory.magnet_id)
        .where(Magnet.user_id == user_id)
    )
    history_count = await db.scalar(
        select(func.count()).select_from(
            owned_history.with_only_columns(MagnetHistory.id).subquery()
        )
    )
    recent = await db.execute(
        owned_history.add_columns(Word, Magnet, status)
        .join(Word, Word.id == Magnet.word_id)
        .where(MagnetHistory.status_id != Status.INITIAL)
        .order_by(MagnetHistory.id.desc())
        .limit(8)
    )
    return ProgressView(
        total=sum(counts.values()),
        statuses=StatusTotals(**counts),
        units=await list_units(db, user_id),
        recent=[
            RecentView(
                word=word_view(word, magnet, current), history=HistoryView.model_validate(entry)
            )
            for entry, word, magnet, current in recent
        ],
        history_count=history_count or 0,
    )


async def prune_study_records(sessions: async_sessionmaker[AsyncSession]) -> None:
    expired = (
        select(StudySession.id)
        .where(StudySession.expires_at <= datetime.now(UTC))
        .order_by(StudySession.expires_at)
        .limit(1000)
        .with_for_update(skip_locked=True)
    )
    async with sessions.begin() as db:
        await db.execute(delete(StudySession).where(StudySession.id.in_(expired)))
