"""Provenance endpoints: import batches, audit log, version history."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from sbc.api.deps import PaginationDep, SessionDep
from sbc.api.schemas import (
    AuditLogRead,
    ImportBatchRead,
    Page,
    ProvenanceRead,
    RecordVersionRead,
)
from sbc.models.enums import ImportStatus
from sbc.services import imports as import_svc
from sbc.services import provenance as prov_svc

router = APIRouter(prefix="/provenance", tags=["provenance"])


@router.get("/import-batches", response_model=Page[ImportBatchRead], summary="List import batches")
async def list_import_batches(
    session: SessionDep,
    page: PaginationDep,
    data_source_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[ImportStatus | None, Query()] = None,
) -> Page[ImportBatchRead]:
    items, total = await import_svc.list_import_batches(
        session,
        data_source_id=data_source_id,
        status=status,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[ImportBatchRead.model_validate(i) for i in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/import-batches/{batch_id}", response_model=ImportBatchRead)
async def get_import_batch(batch_id: uuid.UUID, session: SessionDep) -> ImportBatchRead:
    return ImportBatchRead.model_validate(await import_svc.get_import_batch(session, batch_id))


@router.get("/audit-log", response_model=Page[AuditLogRead], summary="Query the audit log")
async def list_audit_log(
    session: SessionDep,
    page: PaginationDep,
    entity_table: Annotated[str | None, Query(examples=["taxonomy.taxa"])] = None,
    entity_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Page[AuditLogRead]:
    items, total = await prov_svc.list_audit_log(
        session,
        entity_table=entity_table,
        entity_id=entity_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[AuditLogRead.model_validate(i) for i in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/records/{entity_table}/{entity_id}",
    response_model=ProvenanceRead,
    summary="Full provenance of a scientific record",
)
async def get_record_provenance(
    entity_table: str, entity_id: uuid.UUID, session: SessionDep
) -> ProvenanceRead:
    return ProvenanceRead.model_validate(
        await prov_svc.get_provenance(session, entity_table, entity_id)
    )


@router.get(
    "/records/{entity_table}/{entity_id}/versions",
    response_model=list[RecordVersionRead],
    summary="Superseded versions of a scientific record",
)
async def get_record_versions(
    entity_table: str, entity_id: uuid.UUID, session: SessionDep
) -> list[RecordVersionRead]:
    prov_svc.resolve_entity_table(entity_table)
    versions = await prov_svc.list_versions(session, entity_table, entity_id)
    return [RecordVersionRead.model_validate(v) for v in versions]


@router.get("/audited-entities", response_model=list[str], summary="Tables with audit trails")
async def audited_entities() -> list[str]:
    return sorted(prov_svc.audited_tables())
