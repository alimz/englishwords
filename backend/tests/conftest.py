import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

BACKEND = Path(__file__).resolve().parents[1]


def run_migration(
    database_url: str, *args: str, **environment: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env={**os.environ, "APP_ENV": "test", "DATABASE_URL": database_url, **environment},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


async def _execute_admin_ddl(admin_url: str, statement: str) -> None:
    engine = create_async_engine(
        admin_url, isolation_level="AUTOCOMMIT", poolclass=NullPool, hide_parameters=True
    )
    try:
        async with engine.connect() as connection:
            await connection.execute(text(statement))
    finally:
        await engine.dispose()


@pytest.fixture
def postgres_database() -> Iterator[str]:
    admin = os.environ.get("TEST_DATABASE_URL")
    if not admin:
        pytest.skip("Set TEST_DATABASE_URL to an isolated PostgreSQL admin URL with CREATEDB")
    url = make_url(admin)
    if url.drivername != "postgresql+asyncpg" or url.database != "postgres":
        pytest.fail(
            "TEST_DATABASE_URL must be an async PostgreSQL connection to the postgres admin database"
        )
    # The identifier is a fixed prefix and a random UUID, never input from the environment.
    name = f"englishwords_test_{uuid4().hex}"
    asyncio.run(_execute_admin_ddl(admin, f"CREATE DATABASE {name}"))
    try:
        yield url.set(database=name).render_as_string(hide_password=False)
    finally:
        asyncio.run(_execute_admin_ddl(admin, f"DROP DATABASE {name}"))


@pytest.fixture
def migrated_database(postgres_database: str) -> str:
    result = run_migration(postgres_database, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    return postgres_database
