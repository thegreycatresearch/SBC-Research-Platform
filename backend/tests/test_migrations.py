"""Migration tests: full upgrade/downgrade cycle and model/schema drift detection.

These run against a *separate* throw-away database so they never interfere
with the transactional fixtures used by the other tests.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from sbc.models import Base, Schema
from tests.conftest import _database_reachable, _recreate_database, _run_alembic

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def migration_db_url(test_db_url: str) -> Iterator[str]:
    if not _database_reachable(test_db_url):
        pytest.skip("PostgreSQL not reachable")
    url = make_url(test_db_url)
    url = url.set(database=f"{url.database}_migrations")
    rendered = url.render_as_string(hide_password=False)
    asyncio.run(_recreate_database(rendered))
    yield rendered


def _schemas(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return set(
                conn.execute(text("SELECT schema_name FROM information_schema.schemata")).scalars()
            )
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade_cycle(migration_db_url: str) -> None:
    _run_alembic(migration_db_url, "upgrade", "head")
    assert set(Schema.ALL) <= _schemas(migration_db_url)

    engine = create_engine(migration_db_url)
    try:
        insp = inspect(engine)
        for table in Base.metadata.sorted_tables:
            assert insp.has_table(table.name, schema=table.schema), table.fullname
        with engine.connect() as conn:
            acc = conn.execute(text("SELECT core.next_accession('TAX')")).scalar_one()
            assert acc == "SBC-TAX-00000001"
            acc2 = conn.execute(text("SELECT core.next_accession('TAX')")).scalar_one()
            assert acc2 == "SBC-TAX-00000002"
    finally:
        engine.dispose()

    _run_alembic(migration_db_url, "downgrade", "base")
    remaining = _schemas(migration_db_url) & set(Schema.ALL)
    assert remaining == set(), f"downgrade left schemas behind: {remaining}"

    _run_alembic(migration_db_url, "upgrade", "head")
    assert set(Schema.ALL) <= _schemas(migration_db_url)


def test_models_match_migrations_exactly(migration_db_url: str) -> None:
    """Autogenerate must find nothing to do: models and migrations are in sync."""
    _run_alembic(migration_db_url, "upgrade", "head")
    engine = create_engine(migration_db_url)
    try:
        with engine.connect() as conn:
            ctx = MigrationContext.configure(
                conn,
                opts={
                    "compare_type": True,
                    "compare_server_default": True,
                    "include_schemas": True,
                    "include_name": lambda name, type_, parent: (
                        name in Schema.ALL if type_ == "schema" else True
                    ),
                },
            )
            diff = compare_metadata(ctx, Base.metadata)
    finally:
        engine.dispose()
    assert diff == [], "\n".join(str(d) for d in diff)
