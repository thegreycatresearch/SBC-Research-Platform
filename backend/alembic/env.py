"""Alembic environment.

* The URL comes from ``SBC_DATABASE_URL`` (or ``-x url=...`` on the command line),
  never from ``alembic.ini``.
* Only objects in the SBC schemas are considered; PostGIS' own tables
  (``spatial_ref_sys``, ``tiger``, ``topology``) are ignored.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import sbc.models  # noqa: F401  (registers every table on Base.metadata)
from sbc.core.config import get_settings
from sbc.models.base import Base, Schema

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

_IGNORED_SCHEMAS = {"tiger", "tiger_data", "topology", "public", "information_schema"}


def _database_url() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    return x_args.get("url") or get_settings().sqlalchemy_database_url


def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
    if type_ == "schema":
        return name in Schema.ALL
    if type_ == "table":
        schema = parent_names.get("schema_name")
        return schema in Schema.ALL
    return True


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    if type_ == "table" and getattr(obj, "schema", None) in _IGNORED_SCHEMAS:
        return False
    return True


def _configure(connection: Connection | None = None, url: str | None = None) -> None:
    context.configure(
        connection=connection,
        url=url,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        compare_type=True,
        compare_server_default=True,
        version_table="alembic_version",
        literal_binds=connection is None,
        dialect_opts={"paramstyle": "named"},
    )


def run_migrations_offline() -> None:
    _configure(url=_database_url())
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = async_engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
