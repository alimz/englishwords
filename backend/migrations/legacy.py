"""Frozen compatibility checks for the Flask schema adopted by revision 88f4a631d7e0."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import REGCLASS

LEGACY_COLUMNS: dict[str, set[str]] = {
    "users": {"id", "email", "password", "fullname", "timestamp"},
    "words": {
        "id",
        "word_en",
        "word_fa",
        "pron",
        "dsc_en",
        "book_id",
        "unit_id",
        "marked_w",
        "num_sound",
        "exam_en",
        "exam_fa",
    },
    "magnets": {"id", "word_id", "user_id", "fetch", "selected", "timestamp"},
    "magnet_histories": {"id", "magnet_id", "status_id", "timestamp"},
    "magnet_history_status": {"id", "title"},
}


def inspect_legacy(connection: sa.Connection) -> sa.MetaData | None:
    inspector = sa.inspect(connection)
    present = {name for name in LEGACY_COLUMNS if inspector.has_table(name)}
    if not present:
        return None
    if missing := LEGACY_COLUMNS.keys() - present:
        raise RuntimeError(
            f"Incomplete legacy schema. Missing tables: {', '.join(sorted(missing))}"
        )

    metadata = sa.MetaData()
    metadata.reflect(connection, only=list(LEGACY_COLUMNS))
    problems = []
    for name in sorted(present):
        table = metadata.tables[name]
        if missing := LEGACY_COLUMNS[name] - set(table.columns.keys()):
            problems.append(f"{name} missing columns: {', '.join(sorted(missing))}")
        if list(table.primary_key.columns.keys()) != ["id"]:
            problems.append(f"{name} must have id as its primary key")
        if not sequence_for(connection, name):
            problems.append(f"{name}.id must have an owned PostgreSQL sequence")
    if problems:
        raise RuntimeError("Unrecognized legacy schema:\n" + "\n".join(problems))
    return metadata


def sequence_for(connection: sa.Connection, table: str) -> str | None:
    return connection.scalar(sa.select(sa.func.pg_get_serial_sequence(table, "id")))


def advance_id_sequences(connection: sa.Connection, tables: Sequence[sa.Table]) -> None:
    for table in tables:
        maximum = connection.scalar(sa.select(sa.func.max(table.c.id)))
        if maximum is None:
            continue
        sequence = sa.cast(sequence_for(connection, table.name), REGCLASS)
        current = connection.scalar(sa.select(sa.func.pg_sequence_last_value(sequence)))
        if current is None or current <= maximum:
            connection.execute(sa.select(sa.func.setval(sequence, maximum, True)))


def incompatible_rows(connection: sa.Connection, metadata: sa.MetaData) -> list[str]:
    users, words, magnets, histories, statuses = (
        metadata.tables[name]
        for name in ("users", "words", "magnets", "magnet_histories", "magnet_history_status")
    )
    problems = []
    by_email = sa.func.lower(sa.func.btrim(users.c.email))
    for description, statement in (
        (
            "duplicate normalized user emails (conflicting user IDs)",
            sa.select(sa.func.min(users.c.id), sa.func.max(users.c.id), sa.func.count())
            .group_by(by_email)
            .having(sa.func.count() > 1)
            .order_by(sa.func.min(users.c.id)),
        ),
        (
            "duplicate magnets (user ID, word ID, first magnet ID, last magnet ID, total)",
            sa.select(
                magnets.c.user_id,
                magnets.c.word_id,
                sa.func.min(magnets.c.id),
                sa.func.max(magnets.c.id),
                sa.func.count(),
            )
            .group_by(magnets.c.user_id, magnets.c.word_id)
            .having(sa.func.count() > 1)
            .order_by(sa.func.min(magnets.c.id)),
        ),
        (
            "magnets with absent owners or words, negative exposures, or unsupported selection values (magnet IDs)",
            sa.select(magnets.c.id)
            .select_from(
                magnets.outerjoin(users, magnets.c.user_id == users.c.id).outerjoin(
                    words, magnets.c.word_id == words.c.id
                )
            )
            .where(
                sa.or_(
                    users.c.id.is_(None),
                    words.c.id.is_(None),
                    magnets.c.fetch < 0,
                    magnets.c.selected.not_in((0, 1)),
                )
            )
            .order_by(magnets.c.id),
        ),
        (
            "history rows with absent magnets or unsupported statuses (history IDs)",
            sa.select(histories.c.id)
            .select_from(
                histories.outerjoin(magnets, histories.c.magnet_id == magnets.c.id).outerjoin(
                    statuses, histories.c.status_id == statuses.c.id
                )
            )
            .where(
                sa.or_(
                    magnets.c.id.is_(None),
                    statuses.c.id.is_(None),
                    ~histories.c.status_id.between(1, 4),
                )
            )
            .order_by(histories.c.id),
        ),
    ):
        sample = connection.execute(statement.limit(20)).all()
        if sample:
            problems.append(f"{description}: {sample}")
    return problems
