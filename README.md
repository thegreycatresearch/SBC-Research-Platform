# SBC Research Platform

**Borneo Bay Cat Biodiversity & Genomics Information System**

An independent, open scientific information platform inspired by the architecture
of NCBI, GBIF and Ensembl - initially focused on the Bornean bay cat
(*Catopuma badia*, IUCN Endangered) and the biodiversity of Borneo.

> Status: **Phase 1 - core architecture & database engine** (roadmap Prompt 01) is
> implemented and tested. Taxonomy, biodiversity, geospatial, literature,
> genomics, sequence repository, analysis engine and the web portal follow in
> subsequent phases. See [Roadmap](#roadmap).

## What exists today

| Area | Status |
| --- | --- |
| Monorepo layout (`backend/`, `frontend/`, `docs/`, Docker, CI) | done |
| FastAPI application with structured JSON logging, request IDs, RFC 9457 errors | done |
| Centralised configuration via environment variables (`SBC_*`) | done |
| PostgreSQL 16 + PostGIS schema across 11 PostgreSQL schemas / 20 tables | done |
| UUID primary keys + citeable `SBC-<PREFIX>-NNNNNNNN` accessions assigned by the database | done |
| Mandatory provenance on every scientific record (data source, import batch, raw payload) | done |
| Raw import staging separated from normalised records | done |
| Automatic audit log and version history for scientific records | done |
| Sensitive wildlife coordinate policy (public / generalized / restricted) | done (policy + unit tests; coordinate-serving endpoints come with the biodiversity module) |
| Alembic migrations with up/down/up and drift tests | done |
| Health/readiness probes, data-source registry and provenance API | done |
| Taxonomy connectors (NCBI / GBIF / CoL), occurrence importers, genomics, sequences, literature, analysis, frontend | **not yet** |

No biological records are shipped. The only seeded data are descriptions of
well-known external data providers (NCBI, GBIF, Catalogue of Life, ...).

## Quick start

Prerequisites: Docker (with Compose v2). For local development also
[uv](https://docs.astral.sh/uv/) and Python 3.12+.

### Run the full stack with Docker

```bash
cp .env.example .env            # adjust passwords if you like
docker compose up --build -d    # db (PostGIS) -> migrate+seed -> api
curl -s localhost:8000/api/v1/health/ready | jq
open http://localhost:8000/docs
```

### Develop locally

```bash
cp .env.example .env
make db-up          # PostGIS only, on localhost:5432
make install        # uv sync in backend/
make migrate        # alembic upgrade head
make seed           # register well-known data sources
make serve          # API on http://localhost:8000 with reload
make test           # full test-suite (creates/drops the sbc_test database)
```

Or without `make`:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run sbc seed-data-sources
uv run sbc serve --reload
uv run pytest
```

## API overview (v1)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/health` | liveness |
| `GET /api/v1/health/ready` | readiness: database, PostGIS, migration state (503 if not ready) |
| `GET/POST /api/v1/data-sources`, `GET/PATCH /api/v1/data-sources/{id\|accession\|code}` | registry of data providers |
| `GET /api/v1/provenance/import-batches[/{id}]` | import runs |
| `GET /api/v1/provenance/audit-log` | audit trail (filter by entity) |
| `GET /api/v1/provenance/records/{schema.table}/{id}` | full provenance of any scientific record |
| `GET /api/v1/provenance/records/{schema.table}/{id}/versions` | superseded versions |
| `GET /api/v1/provenance/audited-entities` | tables that carry audit trails |

Interactive docs: `/docs` and `/redoc`. Errors use `application/problem+json`.
Every response carries an `X-Request-ID` header that is also stored on audit rows.

## Repository layout

```
backend/            FastAPI service (Python 3.12+, SQLAlchemy 2, Alembic, PostGIS)
  src/sbc/core/     config, logging, exceptions, identifiers, sensitivity policy, request context
  src/sbc/models/   SQLAlchemy models, one module per PostgreSQL schema
  src/sbc/db/       engine/session, audit & versioning listeners
  src/sbc/services/ business logic (data sources, imports, provenance, migrations)
  src/sbc/api/      FastAPI app, middleware, error handlers, v1 routers, schemas
  alembic/          migrations
  tests/            pytest suite (unit + PostGIS-backed)
frontend/           reserved for the React/TypeScript portal (Prompt 09)
docs/               ARCHITECTURE.md, DATABASE_SCHEMA.md
docker-compose.yml  local stack
.github/workflows/  CI (lint, migrations, tests, image build)
```

## Documentation

* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - system design, identifier strategy, provenance, audit, sensitivity policy, extension points
* [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) - every schema, table, constraint and index
* [CONTRIBUTING.md](CONTRIBUTING.md) - development workflow, migrations, tests, scientific-integrity rules

## Scientific integrity principles

1. **No fabricated records.** The platform ships without biological data; records
   enter only through importers or curation, with their source recorded.
2. **Provenance is mandatory.** `data_source_id` is `NOT NULL` on every scientific table.
3. **Raw before normalised.** Imported payloads are stored verbatim in `staging.raw_records`
   and linked from the normalised row.
4. **Authorities may disagree.** Taxonomic concepts are stored per source and cross-referenced,
   never silently merged.
5. **Observed is not inferred.** Occurrences carry `evidence_type` (observed / inferred / predicted)
   and a verification status.
6. **Protect sensitive wildlife.** Locations default to `generalized`; exact coordinates leave
   the platform only for authorised callers.
7. **Everything is auditable.** Inserts, updates and deletes of scientific records are logged
   with request id and actor; superseded versions are kept.

## Roadmap

1. Core architecture & database engine - **this release**
2. Taxonomy database (NCBI Taxonomy, GBIF Backbone, Catalogue of Life)
3. Biodiversity & occurrence database (Darwin Core, GBIF, iNaturalist)
4. Geospatial & habitat intelligence
5. Scientific literature & knowledge base
6. Genomics & genetic resources
7. Nucleotide & protein repository
8. Bioinformatics analysis engine
9. Scientific portal & global search (React)
10. Integration, security & production readiness

## License

MIT - see `backend/pyproject.toml`. External data remain under their providers' licences,
which are recorded per data source and per record.
