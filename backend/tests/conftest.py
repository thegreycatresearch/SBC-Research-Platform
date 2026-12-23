"""Shared fixtures.

Database tests run against a dedicated database (``SBC_TEST_DATABASE_URL`` or
``<database>_test``) that is dropped and recreated per test-session and
migrated with Alembic. Each test runs inside a transaction that is rolled
back, so tests never see each other's data.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import sbc.db  # noqa: F401  (registers audit listeners)
from sbc.api.deps import get_session
from sbc.core import context
from sbc.core.config import Environment, LogFormat, Settings
from sbc.db.session import Database
from sbc.main import create_app
from sbc.models.core import DataSource
from sbc.models.enums import DataSourceType

BACKEND_ROOT = Path(__file__).resolve().parents[1]

os.environ.setdefault("SBC_ENVIRONMENT", "test")


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(environment=Environment.TEST, log_format=LogFormat.CONSOLE, log_level="WARNING")


@pytest.fixture(scope="session")
def test_db_url(settings: Settings) -> str:
    return settings.sqlalchemy_test_database_url


def _run_alembic(url: str, direction: str, target: str) -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.cmd_opts = argparse.Namespace(x=[f"url={url}"])
    if direction == "upgrade":
        command.upgrade(cfg, target)
    else:
        command.downgrade(cfg, target)


async def _recreate_database(url: str) -> None:
    parsed = make_url(url)
    admin_url = parsed.set(database="postgres")
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": parsed.database},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{parsed.database}"'))
            await conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    finally:
        await engine.dispose()


def _database_reachable(url: str) -> bool:
    async def probe() -> bool:
        engine = create_async_engine(make_url(url).set(database="postgres"))
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False
        finally:
            await engine.dispose()

    return asyncio.run(probe())


@pytest.fixture(scope="session")
def migrated_database(test_db_url: str) -> Iterator[str]:
    if not _database_reachable(test_db_url):
        pytest.skip(f"PostgreSQL not reachable at {make_url(test_db_url).render_as_string()}")
    asyncio.run(_recreate_database(test_db_url))
    _run_alembic(test_db_url, "upgrade", "head")
    yield test_db_url


@pytest.fixture(scope="session")
async def database(settings: Settings, migrated_database: str) -> AsyncIterator[Database]:
    db = Database(settings, url=migrated_database)
    yield db
    await db.dispose()


@pytest.fixture
async def session(database: Database) -> AsyncIterator[AsyncSession]:
    """A session inside an outer transaction that is always rolled back."""
    async with database.engine.connect() as conn:
        await conn.begin()
        async_session = AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield async_session
        finally:
            await async_session.close()
            await conn.rollback()


@pytest.fixture
async def client(
    settings: Settings, database: Database, session: AsyncSession
) -> AsyncIterator[AsyncClient]:
    app = create_app(settings=settings, database=database)

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session
        await session.flush()

    app.dependency_overrides[get_session] = override_session
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
def request_ctx() -> Iterator[str]:
    with context.request_context(actor="tests") as rid:
        yield rid


@asynccontextmanager
async def expect_integrity_error(session: AsyncSession, match: str) -> AsyncIterator[None]:
    """Run a flush that must violate a constraint, rolling back only that savepoint."""
    with pytest.raises(IntegrityError, match=match):
        async with session.begin_nested():
            yield


@pytest.fixture
async def data_source(session: AsyncSession) -> DataSource:
    source = DataSource(
        code="test_source",
        name="Test source (demonstration only)",
        source_type=DataSourceType.MANUAL_CURATION,
        license="CC0",
    )
    session.add(source)
    await session.flush()
    return source
