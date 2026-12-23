# SBC Research Platform - Architecture

This document describes the technical foundation delivered in Phase 1 and the
rules every later module must follow.

## 1. Goals and constraints

* An NCBI-style *information system*: many resource types (taxa, occurrences,
  sequences, publications, analyses) that are individually citeable and richly
  cross-linked.
* Every record must be traceable to a source, an import run and the raw payload.
* New scientific modules must plug in without redesigning the core.
* Threatened-species locations must be protected by default.
* Nothing is fabricated: the platform ships empty of biological data.

## 2. System overview

```
                 ┌──────────────────────────┐
  Browser /      │  frontend/ (Prompt 09)   │
  API clients ──▶│  React + TypeScript      │
                 └────────────┬─────────────┘
                              │ HTTPS / JSON (problem+json errors, X-Request-ID)
                 ┌────────────▼─────────────┐
                 │  backend/ FastAPI        │
                 │  api/      routers, schemas, middleware, error handlers
                 │  services/ business logic (importers, provenance, ...)
                 │  models/   SQLAlchemy 2 (one module per PostgreSQL schema)
                 │  db/       async engine, sessions, audit listeners
                 │  core/     config, logging, exceptions, identifiers, sensitivity
                 └────────────┬─────────────┘
                              │ SQLAlchemy async (psycopg 3)
                 ┌────────────▼─────────────┐
                 │  PostgreSQL 16 + PostGIS │  11 schemas, 20 tables (Phase 1)
                 └──────────────────────────┘
```

### Technology choices

| Concern | Choice | Why |
| --- | --- | --- |
| Web framework | FastAPI | async, OpenAPI out of the box, Pydantic validation |
| ORM / migrations | SQLAlchemy 2 (async) + Alembic | mature, typed `Mapped[]` models, autogenerate with drift tests |
| Driver | psycopg 3 | one driver for sync (Alembic) and async (API); PostGIS friendly |
| Spatial | PostGIS + GeoAlchemy2 | industry standard; raster/vector analysis later |
| Config | pydantic-settings | typed env vars, `.env` for dev, no secrets in code |
| Logging | structlog | structured JSON logs with request id bound via contextvars |
| Packaging | uv + `pyproject.toml` | fast, lock file, reproducible Docker builds |

## 3. Code layout and layering

```
sbc.core      ──▶ no dependencies on other sbc packages
sbc.models    ──▶ core
sbc.db        ──▶ core, models            (engine, sessions, audit listeners)
sbc.services  ──▶ core, models, db        (business logic; no HTTP types)
sbc.api       ──▶ everything above        (thin HTTP layer)
```

Routers never contain business logic; services never import FastAPI. Importers
(later phases) live in `sbc.services.<module>.importers` and use the helpers in
`sbc.services.imports` so every import produces an `ImportBatch` and
`RawRecord`s.

## 4. Database design

### 4.1 Schemas as module boundaries

Each scientific module owns a PostgreSQL schema (`taxonomy`, `biodiversity`,
`geo`, `genomics`, `sequences`, `literature`, `projects`, `analysis`).
Cross-cutting concerns live in `core` (sources, datasets, external identifiers,
accession sequences), `staging` (raw payloads) and `audit`.

Adding a module = adding a schema, its models, an Alembic revision and a
router. The `core` schema is not modified; polymorphic link tables
(`core.external_identifiers`, `literature.publication_links`,
`analysis.analysis_entity_links`) reference entities by
`(entity_table, entity_id)` so new entity types need no schema change there.

### 4.2 Identifier strategy

| Identifier | Form | Role |
| --- | --- | --- |
| `id` | UUID v4 | primary key; generated client-side (known before flush, safe for offline imports), `gen_random_uuid()` fallback for raw SQL |
| `accession` | `SBC-<PREFIX>-NNNNNNNN` | stable, human-readable, citeable; assigned by `core.next_accession(prefix)` from a per-prefix sequence; never reused |
| external identifiers | as issued by the authority | preserved verbatim in `core.external_identifiers` with their source and retrieval date; **never** used as SBC primary keys because other authorities may merge or retire them |

Prefixes: `SRC` data source, `DSET` dataset, `TAX` taxon, `ORG` organism,
`LOC` location, `OCC` occurrence, `SAMP` sample, `GRES` genetic resource,
`SEQ` sequence, `PUB` publication, `PRJ` project, `ANL` analytical result.

### 4.3 Provenance model

```
core.data_sources ──1:n──▶ core.import_batches ──1:n──▶ staging.raw_records
        ▲                          ▲                            ▲
        │ data_source_id (NOT NULL)│ import_batch_id            │ raw_record_id
        └──────────────────────────┴────────────────────────────┘
                     every scientific record (ProvenanceMixin)
```

* `data_source_id` is mandatory - a record cannot exist without saying where it
  came from. Internal work is a data source too (`internal_project`,
  `manual_curation`).
* `staging.raw_records` keeps the payload verbatim (JSONB + SHA-256). The
  normalised row points back to it; the raw row points forward to the normalised
  row once processed (`normalized_table`, `normalized_id`).
* `source_record_id`, `source_url`, `retrieved_at`, `license` are on every
  record for direct attribution.

### 4.4 Audit trail and versioning

Models with `__sbc_audited__ = True` (everything built on
`ScientificRecordMixin`, plus `projects.research_projects`) are handled by a
`Session.before_flush` listener (`sbc.db.audit`):

| Event | `audit.audit_log` | `audit.record_versions` | `version` column |
| --- | --- | --- | --- |
| insert | row with full new state | - (v1 is the live row) | 1 |
| update | row with `{col: {old, new}}` diff | snapshot of the superseded state | +1 |
| delete | row with last state | snapshot of the last state | unchanged |

Both tables store `actor` and `request_id`, taken from `sbc.core.context`
(contextvars bound by the HTTP middleware, or explicitly by CLI/jobs). The
full history of a record is therefore `record_versions` + the current row.

Limitation: the previous value of an attribute is only known if it was loaded
in the session (standard for the configured sessions, which do not expire on
commit). Bulk `UPDATE ... WHERE` statements bypass the ORM and are not audited;
services must not use them on audited tables.

### 4.5 Constraints and indexes

Validation is enforced in the database, not only in Pydantic: check
constraints for date ordering, non-negative counts, ISO country codes, DOI /
PMID / SHA-256 formats, synonym consistency, sequence storage consistency;
unique constraints with `NULLS NOT DISTINCT` where NULL participates (taxon
names at root level). Indexes cover every foreign key used in joins, the usual
lookups (`lower(name)`, DOI, PMID, catalog numbers) and a GiST index on
`geo.locations.geom`. See `docs/DATABASE_SCHEMA.md`.

### 4.6 Sequence storage

Sequence content is stored inline only when ≤ 100 kb; otherwise the row holds a
`storage_uri` (file or object store) and checksums. This keeps PostgreSQL rows
small and lets the sequence repository module add storage drivers without
changing the metadata model.

## 5. Sensitive wildlife coordinates

`geo.locations.sensitivity` ∈ {`public`, `generalized`, `restricted`}, default
**generalized**. `sbc.core.sensitivity.coordinates_for_public` implements the
policy applied before any coordinate leaves the API:

* `public` → exact coordinates;
* `generalized` → snapped to the centre of a grid cell
  (`SBC_SENSITIVE_COORDINATE_GRID_DEGREES`, default 0.1° ≈ 11 km), with the
  reported uncertainty raised to at least the cell radius; deterministic so
  repeated queries cannot be averaged back;
* `restricted` → coordinates withheld.

Only callers verified by the forthcoming RBAC layer may pass `authorized=True`.
Responses carry `is_generalized` / `is_withheld` so clients render honestly.
The exact geometry is still stored and indexed for internal spatial analysis.

## 6. Request lifecycle

1. `RequestContextMiddleware` assigns/propagates `X-Request-ID`, binds it (and
   later the authenticated actor) into contextvars and structlog.
2. Dependencies hand the route an `AsyncSession` from the application's
   `Database`; the session commits on success and rolls back on error.
3. Services raise `sbc.core.exceptions.SBCError` subclasses; handlers in
   `sbc.api.errors` render RFC 9457 problem details (also for validation,
   integrity and connectivity errors).
4. Audit rows written during the flush carry the request id.

## 7. Configuration

All settings are `SBC_*` environment variables (see `.env.example`), loaded by
`sbc.core.config.Settings`. `.env` is git-ignored. Only
`postgresql+psycopg://` URLs are accepted. The test database defaults to
`<database>_test` and is dropped/recreated by the test-suite.

## 8. Testing strategy

* Unit tests for config, identifiers and the sensitivity policy (no DB).
* PostGIS-backed tests for constraints, audit/versioning, import lifecycle and
  the API, each wrapped in a rolled-back transaction with nested savepoints for
  expected constraint violations.
* Migration tests on a separate database: upgrade → downgrade → upgrade, and an
  autogenerate drift check that fails if models and migrations diverge.

## 9. Extension checklist for new modules

1. Create `sbc/models/<module>.py` using `ScientificRecordMixin` +
   `AccessionMixin` (add a prefix to `AccessionPrefix` and to the migration's
   sequence list).
2. Keep external identifiers in `core.external_identifiers`.
3. Write importers with `sbc.services.imports` (batch → raw record → normalised
   row → `mark_raw_normalized`).
4. `make revision m="..."`, review the migration, run `make test` (drift test).
5. Add Pydantic schemas and a router under `sbc/api/v1/`.
6. Document the tables in `docs/DATABASE_SCHEMA.md`.

## 10. Known limitations (Phase 1)

* No authentication/authorisation yet; `actor` is only populated by CLI jobs.
  Write endpoints (`POST/PATCH /data-sources`) are therefore unprotected and
  intended for trusted environments until Prompt 10.
* No coordinate-serving endpoints yet (policy exists, locations API comes with
  the biodiversity module).
* No connectors to external authorities yet.
* Rate limiting, backups and monitoring are scheduled for Prompt 10.
