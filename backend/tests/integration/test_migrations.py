import asyncio
from datetime import UTC, datetime
from pathlib import Path

import bcrypt
import pytest
from conftest import run_migration
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.db.session import create_database
from app.models import Magnet, MagnetHistory, MagnetHistoryStatus, User, Word
from scripts.import_vocabulary import import_vocabulary

LEGACY = "88f4a631d7e0"
FIXTURE = Path(__file__).resolve().parents[2] / "scripts" / "fixtures" / "vocabulary.csv"


@pytest.mark.parametrize("stamped", [True, False])
async def test_upgrade_preserves_legacy_rows(postgres_database: str, stamped: bool) -> None:
    result = await asyncio.to_thread(run_migration, postgres_database, "upgrade", LEGACY)
    assert result.returncode == 0, result.stderr
    database = create_database(postgres_database)
    legacy_password = bcrypt.hashpw(b"synthetic legacy password", bcrypt.gensalt()).decode()
    try:
        async with database.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password, fullname, timestamp) "
                    "VALUES (17, 'Old@Example.org', :legacy_pass, 'Old Learner', '2020-03-01 09:00')"
                ),
                {"legacy_pass": legacy_password},
            )
            await connection.execute(
                text(
                    "INSERT INTO words (id, word_en, word_fa, pron, dsc_en, book_id, unit_id, marked_w, num_sound, exam_en, exam_fa) "
                    "VALUES (35, 'sail', 'بادبان', '/se\N{LATIN LETTER SMALL CAPITAL I}l/', 'a sheet that catches wind', 2, 4, 1, 7, 'A white sail.', 'یک بادبان سفید.'), "
                    "(43, 'deck', 'عرشه', NULL, NULL, 2, 4, NULL, NULL, '', '')"
                )
            )
            await connection.execute(
                text(
                    'INSERT INTO magnets (id, word_id, user_id, "fetch", selected, timestamp) '
                    "VALUES (57, 35, 17, 32767, 1, '2021-08-03 15:31'), (58, 43, 17, NULL, NULL, NULL)"
                )
            )
            await connection.execute(
                text(
                    "INSERT INTO magnet_history_status (id, title) VALUES (2, 'Not Learned'), (3, 'Review')"
                )
            )
            await connection.execute(
                text(
                    "INSERT INTO magnet_histories (id, magnet_id, status_id, timestamp) "
                    "VALUES (97, 57, 2, '2021-08-04 01:00'), (98, 57, 3, '2021-08-04 01:00')"
                )
            )
            if not stamped:
                # Simulate the legacy application creating its tables directly.
                await connection.execute(text("DROP TABLE alembic_version"))
        result = await asyncio.to_thread(
            run_migration, postgres_database, "upgrade", "head", LEGACY_TIMESTAMP_TIMEZONE=""
        )
        assert result.returncode != 0
        result = await asyncio.to_thread(
            run_migration,
            postgres_database,
            "upgrade",
            "head",
            LEGACY_TIMESTAMP_TIMEZONE="Asia/Tehran",
        )
        assert result.returncode == 0, result.stderr
        async with database.sessions.begin() as session:
            user = await session.get(User, 17)
            assert user is not None
            assert (user.email, user.password, user.fullname, user.timestamp) == (
                "Old@Example.org",
                legacy_password,
                "Old Learner",
                datetime(2020, 3, 1, 5, 30, tzinfo=UTC),
            )
            word = await session.get(Word, 35)
            assert word is not None
            assert (
                word.word_fa,
                word.book_id,
                word.unit_id,
                word.marked_w,
                word.num_sound,
                word.exam_fa,
            ) == (
                "بادبان",
                2,
                4,
                1,
                7,
                "یک بادبان سفید.",
            )
            active = await session.get(Magnet, 57)
            assert active is not None and active.selected is True and active.fetch == 32767
            assert active.timestamp == datetime(2021, 8, 3, 11, 1, tzinfo=UTC)
            active.fetch += 1
            inactive = await session.get(Magnet, 58)
            assert inactive is not None and inactive.selected is False and inactive.fetch == 0
            assert inactive.timestamp is None
            histories = (
                await session.execute(
                    text(
                        "SELECT id, magnet_id, status_id, timestamp FROM magnet_histories ORDER BY id"
                    )
                )
            ).all()
            assert histories[0] == (97, 57, 2, datetime(2021, 8, 3, 20, 30, tzinfo=UTC))
            assert histories[1] == (98, 57, 3, datetime(2021, 8, 3, 20, 30, tzinfo=UTC))
            assert histories[2][:3] == (99, 58, 1)
            new_user = User(
                email="new@example.org", password="unused fixture", fullname="New Learner"
            )
            session.add(new_user)
            await session.flush()
            assert new_user.id > 17
        async with database.sessions() as session:
            assert await session.scalar(select(Magnet.fetch).where(Magnet.id == 57)) == 32768
    finally:
        await database.engine.dispose()


async def test_preflight_stops_conflicting_rows_before_changes(postgres_database: str) -> None:
    assert (
        await asyncio.to_thread(run_migration, postgres_database, "upgrade", LEGACY)
    ).returncode == 0
    database = create_database(postgres_database)
    try:
        async with database.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password, fullname) VALUES "
                    "(3, 'Duplicate@Example.org', 'fixture only', 'First'), "
                    "(4, 'duplicate@example.org', 'fixture only', 'Second')"
                )
            )
            await connection.execute(
                text("INSERT INTO words (id, exam_en, exam_fa) VALUES (5, '', '')")
            )
            await connection.execute(
                text("INSERT INTO magnets (id, user_id, word_id) VALUES (6, 3, 5), (7, 3, 5)")
            )
        result = await asyncio.to_thread(run_migration, postgres_database, "upgrade", "head")
        assert result.returncode != 0
        assert "duplicate normalized user emails" in result.stderr
        assert "duplicate magnets" in result.stderr and "(3, 5, 6, 7, 2)" in result.stderr
        assert "Duplicate@Example.org" not in result.stderr
        async with database.engine.connect() as connection:
            assert (
                await connection.scalar(text("SELECT version_num FROM alembic_version")) == LEGACY
            )
            assert await connection.scalar(text("SELECT count(*) FROM magnets")) == 2
            assert await connection.scalar(text("SELECT to_regclass('auth_sessions')")) is None
    finally:
        await database.engine.dispose()


async def test_fresh_migration_constraints_and_import_rollback(
    migrated_database: str, tmp_path: Path
) -> None:
    result = await asyncio.to_thread(run_migration, migrated_database, "check")
    assert result.returncode == 0, result.stderr
    assert await import_vocabulary(migrated_database, FIXTURE) == 4
    assert await import_vocabulary(migrated_database, FIXTURE) == 0
    conflict = tmp_path / "conflict.csv"
    conflict.write_text(
        "id,word_en,book_id,unit_id\n50,blossom,1,1\n2,changed,1,1\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Word ID 2 conflicts"):
        await import_vocabulary(migrated_database, conflict)
    database = create_database(migrated_database)
    try:
        async with database.sessions.begin() as session:
            assert await session.get(Word, 50) is None
            assert await session.scalar(select(func.count()).select_from(MagnetHistoryStatus)) == 4
            user = User(email="new@example.org", password="unused fixture", fullname="New Learner")
            word = Word(word_en="separate")
            session.add_all([user, word])
            await session.flush()
            assert word.id == 5
            session.add(Magnet(user_id=user.id, word_id=1))
        async with database.sessions.begin() as session:
            magnet_id = await session.scalar(select(Magnet.id).where(Magnet.user_id == user.id))
            forbidden = [
                Magnet(user_id=user.id, word_id=1),
                Magnet(user_id=user.id, word_id=2, fetch=-1),
                Magnet(user_id=user.id, word_id=999),
                MagnetHistory(magnet_id=magnet_id, status_id=99),
                User(email="NEW@example.org", password="unused fixture", fullname="Duplicate"),
            ]
            for record in forbidden:
                with pytest.raises(IntegrityError):
                    # No data from a failed insert should escape the savepoint.
                    async with session.begin_nested():
                        session.add(record)
                        await session.flush()
            assert await session.scalar(select(func.count()).select_from(Magnet)) == 1
    finally:
        await database.engine.dispose()


async def test_two_migration_jobs_serialize_on_a_fresh_database(postgres_database: str) -> None:
    first, second = await asyncio.gather(
        asyncio.to_thread(run_migration, postgres_database, "upgrade", "head"),
        asyncio.to_thread(run_migration, postgres_database, "upgrade", "head"),
    )
    assert first.returncode == second.returncode == 0, first.stderr + second.stderr
    database = create_database(postgres_database)
    try:
        async with database.sessions() as session:
            assert await session.scalar(select(func.count()).select_from(MagnetHistoryStatus)) == 4
    finally:
        await database.engine.dispose()
