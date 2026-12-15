"""Preserve legacy data and enforce ownership, status, and session invariants."""

import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.legacy import (
    LEGACY_COLUMNS,
    advance_id_sequences,
    incompatible_rows,
    inspect_legacy,
)

revision = "20261215_modernize"
down_revision = "88f4a631d7e0"
branch_labels = None
depends_on = None


def enforce_foreign_keys(metadata: sa.MetaData) -> None:
    for table_name, column, target in (
        ("magnets", "word_id", "words"),
        ("magnets", "user_id", "users"),
        ("magnet_histories", "magnet_id", "magnets"),
        ("magnet_histories", "status_id", "magnet_history_status"),
    ):
        table = metadata.tables[table_name]
        for constraint in table.foreign_key_constraints:
            if (
                constraint.column_keys == [column]
                and constraint.referred_table.name == target
                and isinstance(constraint.name, str)
            ):
                op.drop_constraint(constraint.name, table_name, type_="foreignkey")
        op.create_foreign_key(
            f"{table_name}_{column}_fkey", table_name, target, [column], ["id"], ondelete="RESTRICT"
        )
        op.alter_column(table_name, column, nullable=False)


def preserve_timestamps(connection: sa.Connection, metadata: sa.MetaData) -> None:
    timestamp_tables = [metadata.tables[name] for name in ("users", "magnets", "magnet_histories")]
    naive_tables = []
    for table in timestamp_tables:
        column_type = table.c.timestamp.type
        if not isinstance(column_type, sa.DateTime):
            raise RuntimeError(f"{table.name}.timestamp must be a PostgreSQL timestamp.")
        if not column_type.timezone:
            naive_tables.append(table)
    zone = os.environ.get("LEGACY_TIMESTAMP_TIMEZONE")
    for table in naive_tables:
        if not zone and connection.scalar(
            sa.select(sa.exists().where(table.c.timestamp.is_not(None)))
        ):
            raise RuntimeError(
                "Set LEGACY_TIMESTAMP_TIMEZONE to the verified original PostgreSQL wall-clock timezone."
            )
    if naive_tables:
        zone = zone or "UTC"
        timezones = sa.table("pg_timezone_names", sa.column("name", sa.Text))
        valid_zone = sa.select(sa.exists().where(timezones.c.name == zone))
        if not connection.scalar(valid_zone):
            raise RuntimeError(
                "LEGACY_TIMESTAMP_TIMEZONE must name a timezone recognized by PostgreSQL."
            )
        connection.execute(
            sa.select(sa.func.set_config("englishwords.legacy_timezone", zone, True))
        )
    for table in naive_tables:
        op.alter_column(
            table.name,
            "timestamp",
            type_=sa.DateTime(timezone=True),
            postgresql_using="timestamp AT TIME ZONE current_setting('englishwords.legacy_timezone')",
        )
    for name in ("users", "magnets", "magnet_histories"):
        op.alter_column(name, "timestamp", server_default=sa.func.now())


def create_activity_tables() -> None:
    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("csrf_hash", sa.String(64), nullable=False),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_auth_sessions_expiration"),
    )
    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("count", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("count > 0", name="ck_rate_limits_positive_count"),
    )
    op.create_table(
        "exposure_events",
        sa.Column(
            "magnet_id",
            sa.Integer,
            sa.ForeignKey("magnets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("event_id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "study_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("magnet_ids", postgresql.ARRAY(sa.Integer), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_study_sessions_expiration"),
    )
    for table_name, columns in (
        ("auth_sessions", ("user_id", "expires_at")),
        ("rate_limits", ("expires_at",)),
        ("exposure_events", ("created_at",)),
        ("study_sessions", ("user_id", "expires_at")),
    ):
        for column in columns:
            op.create_index(f"ix_{table_name}_{column}", table_name, [column])


def initialize_statuses(connection: sa.Connection, metadata: sa.MetaData) -> None:
    statuses = metadata.tables["magnet_history_status"]
    connection.execute(
        postgresql.insert(statuses)
        .values(
            [
                {"id": 1, "title": "Initial"},
                {"id": 2, "title": "Not Learned"},
                {"id": 3, "title": "Review"},
                {"id": 4, "title": "Learned"},
            ]
        )
        .on_conflict_do_nothing(index_elements=[statuses.c.id])
    )
    magnets = metadata.tables["magnets"]
    histories = metadata.tables["magnet_histories"]
    no_history = ~sa.exists().where(histories.c.magnet_id == magnets.c.id)
    connection.execute(
        histories.insert().from_select(
            ["magnet_id", "status_id"],
            sa.select(magnets.c.id, sa.literal(1)).where(no_history),
        )
    )


def upgrade() -> None:
    connection = op.get_bind()
    metadata = inspect_legacy(connection)
    if metadata is None:
        raise RuntimeError("Legacy baseline was stamped but its tables are missing.")
    connection.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
    connection.execute(
        sa.text(
            "LOCK TABLE users, words, magnets, magnet_histories, magnet_history_status IN ACCESS EXCLUSIVE MODE"
        )
    )
    problems = incompatible_rows(connection, metadata)
    if problems:
        raise RuntimeError(
            "Legacy migration stopped before updating data. Review docs/migration.md.\n"
            + "\n".join(problems)
        )

    preserve_timestamps(connection, metadata)
    op.alter_column("users", "email", type_=sa.String(254))
    op.alter_column("users", "password", type_=sa.String(255))
    op.alter_column("users", "fullname", type_=sa.String(150))
    op.create_index(
        "ux_users_normalized_email", "users", [sa.text("lower(btrim(email))")], unique=True
    )
    for name, kind in (
        ("word_en", sa.String(150)),
        ("word_fa", sa.Text()),
        ("pron", sa.String(150)),
        ("dsc_en", sa.Text()),
        ("book_id", sa.Integer()),
        ("unit_id", sa.Integer()),
        ("marked_w", sa.Integer()),
        ("num_sound", sa.Integer()),
    ):
        op.alter_column("words", name, type_=kind)
    for name in ("exam_en", "exam_fa"):
        op.alter_column("words", name, server_default=sa.text("''"))
    op.create_index("ix_words_book_unit_id", "words", ["book_id", "unit_id", "id"])

    magnets = metadata.tables["magnets"]
    connection.execute(magnets.update().where(magnets.c.fetch.is_(None)).values(fetch=0))
    op.alter_column(
        "magnets", "fetch", type_=sa.BigInteger(), nullable=False, server_default=sa.text("0")
    )
    op.alter_column("magnets", "selected", server_default=None)
    op.alter_column(
        "magnets",
        "selected",
        type_=sa.Boolean(),
        nullable=False,
        server_default=sa.text("true"),
        postgresql_using="coalesce(selected = 1, false)",
    )
    enforce_foreign_keys(metadata)
    op.create_unique_constraint("uq_magnets_user_word", "magnets", ["user_id", "word_id"])
    op.create_check_constraint("ck_magnets_nonnegative_fetch", "magnets", '"fetch" >= 0')
    op.create_check_constraint(
        "ck_magnet_histories_status", "magnet_histories", "status_id BETWEEN 1 AND 4"
    )
    op.create_index("ix_magnets_user_selected_id", "magnets", ["user_id", "selected", "id"])
    op.create_index("ix_magnets_word_id", "magnets", ["word_id"])
    op.create_index(
        "ix_magnet_histories_magnet_id_desc", "magnet_histories", ["magnet_id", sa.text("id DESC")]
    )
    op.create_index("ix_magnet_histories_status_id", "magnet_histories", ["status_id"])

    create_activity_tables()
    advance_id_sequences(connection, [metadata.tables[name] for name in LEGACY_COLUMNS])
    initialize_statuses(connection, metadata)
    advance_id_sequences(connection, [metadata.tables["magnet_history_status"]])


def downgrade() -> None:
    raise RuntimeError("Restoring Flask requires restoring the pre-migration PostgreSQL backup.")
