# SBC Research Platform - Backend

FastAPI + SQLAlchemy 2 (async, psycopg 3) + Alembic + PostgreSQL/PostGIS.

```bash
uv sync                          # install
uv run alembic upgrade head      # migrate (needs SBC_DATABASE_URL or ../.env)
uv run sbc seed-data-sources     # register well-known external data sources
uv run sbc serve --reload        # API on :8000, docs at /docs
uv run pytest                    # tests (uses <database>_test, dropped/recreated)
```

See the repository root [README](../README.md), [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)
and [docs/DATABASE_SCHEMA.md](../docs/DATABASE_SCHEMA.md).
