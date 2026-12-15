import asyncio

from alembic import context
from sqlalchemy import Connection, func, select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.models import User


def migrate(connection: Connection) -> None:
    # Hold the same transaction and serialization lock through revision stamping.
    with connection.begin():
        connection.execute(select(func.pg_advisory_xact_lock(636932798778182530)))
        context.configure(connection=connection, target_metadata=User.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


async def main() -> None:
    engine = create_async_engine(
        str(Settings().database_url), poolclass=NullPool, hide_parameters=True
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise RuntimeError(
        "An online PostgreSQL connection is required to inspect and preserve legacy data."
    )

asyncio.run(main())
