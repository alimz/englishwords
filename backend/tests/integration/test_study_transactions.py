import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.errors import AppError
from app.db.session import Database, create_database
from app.models import ExposureEvent, Magnet, MagnetHistory, User
from app.repositories.catalog import list_words
from app.schemas import PageQuery, Status, UnitView, WordQuery
from app.services import study
from scripts.import_vocabulary import import_vocabulary

FIXTURE = Path(__file__).resolve().parents[2] / "scripts" / "fixtures" / "vocabulary.csv"


@pytest.fixture
async def study_database(migrated_database: str) -> AsyncIterator[Database]:
    database = create_database(migrated_database)
    try:
        await import_vocabulary(migrated_database, FIXTURE)
        async with database.sessions.begin() as session:
            session.add_all(
                [
                    User(
                        id=10,
                        email="first@example.org",
                        password="fixture only",
                        fullname="First Learner",
                    ),
                    User(
                        id=20,
                        email="second@example.org",
                        password="fixture only",
                        fullname="Second Learner",
                    ),
                ]
            )
        yield database
    finally:
        await database.engine.dispose()


async def test_concurrent_unit_selection_and_learning_updates(study_database: Database) -> None:
    async def activate() -> UnitView:
        async with study_database.sessions() as session:
            return await study.set_unit_selection(session, 10, 1, 1, True)

    selections = await asyncio.gather(*(activate() for _ in range(6)))
    assert all(unit.selected_count == 2 for unit in selections)
    async with study_database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Magnet)) == 2
        assert await session.scalar(select(func.count()).select_from(MagnetHistory)) == 2
        assert (await study.set_unit_selection(session, 20, 1, 1, True)).selected_count == 2
        owned = await session.scalar(
            select(Magnet.id).where(Magnet.user_id == 10, Magnet.word_id == 1)
        )
        assert owned is not None

    event = uuid4()

    async def reveal() -> None:
        async with study_database.sessions() as session:
            await study.record_exposure(session, 10, owned, event)

    async def learn() -> None:
        async with study_database.sessions() as session:
            await study.change_status(session, 10, owned, Status.LEARNED)

    await asyncio.gather(reveal(), reveal(), reveal(), learn(), learn())
    async with study_database.sessions() as session:
        magnet = await study.owned_magnet(session, 10, owned)
        assert magnet.fetch == 1
        assert await session.scalar(select(func.count()).select_from(ExposureEvent)) == 1
        assert [
            item.status_id for item in (await study.history(session, 10, owned, PageQuery())).items
        ] == [
            Status.LEARNED,
            Status.INITIAL,
        ]
        with pytest.raises(AppError) as forbidden:
            await study.record_exposure(session, 20, owned, uuid4())
        assert forbidden.value.status == 404
        assert (await study.progress(session, 10)).statuses.learned == 1
        assert (await study.progress(session, 20)).statuses.learned == 0
        assert (await study.set_unit_selection(session, 10, 1, 1, False)).selected_count == 0
        with pytest.raises(AppError) as inactive:
            await study.change_status(session, 10, owned, Status.REVIEW)
        assert inactive.value.status == 409
        assert (await study.set_unit_selection(session, 10, 1, 1, True)).learned_count == 1
        assert (await study.history(session, 10, owned, PageQuery(size=1, page=2))).items[
            0
        ].status_id == Status.INITIAL


async def test_failed_initial_status_insert_rolls_back_magnets(study_database: Database) -> None:
    async with study_database.engine.begin() as connection:
        await connection.execute(
            text(
                "CREATE FUNCTION test_fail_history() RETURNS trigger LANGUAGE plpgsql "
                "AS $$ BEGIN RAISE EXCEPTION 'intentional synthetic fixture failure'; END; $$"
            )
        )
        await connection.execute(
            text(
                "CREATE TRIGGER test_fail_history BEFORE INSERT ON magnet_histories "
                "FOR EACH ROW EXECUTE FUNCTION test_fail_history()"
            )
        )
    with pytest.raises(DBAPIError, match="intentional synthetic fixture failure"):
        async with study_database.sessions() as session:
            await study.set_unit_selection(session, 10, 1, 1, True)
    async with study_database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Magnet)) == 0
        assert await session.scalar(select(func.count()).select_from(MagnetHistory)) == 0


async def test_study_scope_queue_search_and_counter_limit(
    study_database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with study_database.sessions() as session:
        assert (await study.start_study(session, 10, 25)).total == 0
        await study.set_unit_selection(session, 10, 1, 1, True)
        original_limit = study.MAX_CANDIDATES
        monkeypatch.setattr(study, "MAX_CANDIDATES", 1)
        with pytest.raises(AppError) as too_large:
            await study.start_study(session, 10, 25)
        assert too_large.value.status == 409
        monkeypatch.setattr(study, "MAX_CANDIDATES", original_limit)
        snapshot = await study.start_study(session, 10, 25)
        assert snapshot.total == 2
        with pytest.raises(AppError) as forbidden:
            await study.get_queue(session, 20, snapshot.id, PageQuery())
        assert forbidden.value.status == 404
        first = await study.get_queue(session, 10, snapshot.id, PageQuery(size=1))
        second = await study.get_queue(session, 10, snapshot.id, PageQuery(size=1, page=2))
        assert first.total == second.total == 2
        assert {first.items[0].id, second.items[0].id} == {1, 2}
        found = await list_words(session, 10, WordQuery(q="فانوس"))
        assert [word.word_en for word in found.items] == ["lantern"]
        literal = await list_words(session, 10, WordQuery(q="%"))
        assert literal.total == 0
        magnet = found.items[0].magnet
        assert magnet is not None
        await session.execute(
            update(Magnet).where(Magnet.id == magnet.id).values(fetch=study.COUNTER_MAX)
        )
        await session.commit()
        exposure = await study.record_exposure(session, 10, magnet.id, uuid4())
        assert exposure.exposures == study.COUNTER_MAX
        await study.set_unit_selection(session, 10, 1, 1, False)
        remaining = await study.get_queue(session, 10, snapshot.id, PageQuery())
        assert remaining.items == [] and remaining.total == 0
