"""Postgres fixtures. Every test in this folder is marked `postgres` and runs with `poe test-db`.

Uses DOCUAI_TEST_DATABASE_URL (default: the compose database on localhost, database
docuai_test). The database is created if missing, migrated with Alembic once per run,
and every table is truncated after each test.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from docuai.core.settings import get_settings
from docuai.db.tables import Base

URL = os.environ.get(
    "DOCUAI_TEST_DATABASE_URL", "postgresql+asyncpg://docuai:docuai@localhost:5432/docuai_test"
)
BACKEND = Path(__file__).resolve().parents[2]


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    for item in items:
        if Path(str(item.fspath)).is_relative_to(here):
            item.add_marker(pytest.mark.postgres)


async def _ensure_database() -> None:
    url = make_url(URL)
    try:
        admin = await asyncpg.connect(
            user=url.username, password=url.password, host=url.host, port=url.port,
            database="postgres",
        )  # fmt: skip
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.fail(
            f"Postgres is not reachable at {url.host}:{url.port} ({exc}). "
            "Start it with `docker compose up -d db` (docs/open-inputs.md #1).",
            pytrace=False,
        )
    try:
        exists = await admin.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
        if not exists:
            await admin.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await admin.close()


_migrated = False


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    global _migrated
    if not _migrated:
        await _ensure_database()
        os.environ["DOCUAI_DATABASE_URL"] = URL
        get_settings.cache_clear()
        config = Config(str(BACKEND / "alembic.ini"))
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        await asyncio.to_thread(command.upgrade, config, "head")  # env.py runs its own loop
        _migrated = True
    engine = create_async_engine(URL)
    yield engine
    async with engine.begin() as connection:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await engine.dispose()


@pytest.fixture
async def db(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
