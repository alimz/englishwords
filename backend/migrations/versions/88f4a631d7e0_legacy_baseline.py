"""Original Flask schema and adoption of installations without an Alembic stamp.

Revision ID: 88f4a631d7e0
Revises:
Create Date: 2023-10-16 18:26:44.464584

"""

import sqlalchemy as sa
from alembic import op

from migrations.legacy import inspect_legacy

# revision identifiers, used by Alembic.
revision = "88f4a631d7e0"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if inspect_legacy(op.get_bind()) is not None:
        return
    op.create_table(
        "magnet_history_status",
        sa.Column("title", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=100), nullable=False),
        sa.Column("password", sa.String(length=100), nullable=False),
        sa.Column("fullname", sa.String(length=100), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "words",
        sa.Column("word_en", sa.String(length=15), nullable=True),
        sa.Column("word_fa", sa.String(length=82), nullable=True),
        sa.Column("pron", sa.String(length=25), nullable=True),
        sa.Column("dsc_en", sa.String(length=89), nullable=True),
        sa.Column("book_id", sa.SMALLINT(), nullable=True),
        sa.Column("unit_id", sa.SMALLINT(), nullable=True),
        sa.Column("marked_w", sa.SMALLINT(), nullable=True),
        sa.Column("num_sound", sa.SMALLINT(), nullable=True),
        sa.Column("exam_en", sa.TEXT(), nullable=False),
        sa.Column("exam_fa", sa.TEXT(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "magnets",
        sa.Column("word_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("fetch", sa.SMALLINT(), nullable=True),
        sa.Column("selected", sa.SMALLINT(), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["word_id"],
            ["words.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "magnet_histories",
        sa.Column("magnet_id", sa.Integer(), nullable=True),
        sa.Column("status_id", sa.Integer(), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["magnet_id"],
            ["magnets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["status_id"],
            ["magnet_history_status.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    raise RuntimeError("Restoring a legacy schema requires restoring a verified backup.")
