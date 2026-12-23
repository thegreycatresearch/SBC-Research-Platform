"""Command-line entry point: ``sbc <command>``."""

from __future__ import annotations

import argparse
import asyncio
import sys

from sbc.core.config import get_settings
from sbc.core.logging import configure_logging, get_logger

log = get_logger("sbc.cli")


async def _seed_data_sources() -> int:
    import sbc.db  # noqa: F401
    from sbc.core import context
    from sbc.db.session import Database
    from sbc.services.data_sources import get_or_create_by_code
    from sbc.services.reference_sources import WELL_KNOWN_DATA_SOURCES

    database = Database()
    created = 0
    with context.request_context(actor="cli:seed-data-sources"):
        async with database.session() as session:
            for payload in WELL_KNOWN_DATA_SOURCES:
                _, was_created = await get_or_create_by_code(session, payload)
                created += int(was_created)
    await database.dispose()
    log.info("data_sources_seeded", created=created, total=len(WELL_KNOWN_DATA_SOURCES))
    return 0


async def _check_db() -> int:
    from sbc.db.session import Database
    from sbc.services.migrations import migration_status

    database = Database()
    try:
        info = await database.ping()
        migrations = await migration_status(database.engine)
    finally:
        await database.dispose()
    print(f"postgresql: {info['postgresql']}")
    print(f"postgis:    {info['postgis']}")
    print(f"migration:  current={migrations['current']} expected={migrations['expected']}")
    return 0 if migrations["up_to_date"] else 1


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "sbc.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_config=None,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sbc", description="SBC Research Platform CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-data-sources", help="Register well-known external data sources")
    sub.add_parser("check-db", help="Check database connectivity and migration state")
    serve = sub.add_parser("serve", help="Run the API with uvicorn")
    serve.add_argument("--host", default="0.0.0.0")  # noqa: S104
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")

    args = parser.parse_args(argv)
    configure_logging(get_settings())

    if args.command == "seed-data-sources":
        return asyncio.run(_seed_data_sources())
    if args.command == "check-db":
        return asyncio.run(_check_db())
    if args.command == "serve":
        return _serve(args)
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
