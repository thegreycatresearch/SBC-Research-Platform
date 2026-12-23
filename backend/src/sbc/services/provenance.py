"""Provenance, audit trail and version history lookups for any scientific record."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.core.exceptions import NotFoundError, ValidationError
from sbc.models import Base
from sbc.models.audit import AuditLog, RecordVersion
from sbc.models.core import DataSource, ImportBatch


def audited_tables() -> dict[str, type[Base]]:
    """Map ``schema.table`` -> mapped class for every audited model."""
    result: dict[str, type[Base]] = {}
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        if getattr(cls, "__sbc_audited__", False):
            table = mapper.local_table
            result[f"{table.schema}.{table.name}"] = cls
    return result


def resolve_entity_table(entity_table: str) -> type[Base]:
    tables = audited_tables()
    if entity_table not in tables:
        raise ValidationError(
            f"'{entity_table}' is not an audited scientific entity",
            known_tables=sorted(tables),
        )
    return tables[entity_table]


async def get_entity(session: AsyncSession, entity_table: str, entity_id: uuid.UUID) -> Any:
    model = resolve_entity_table(entity_table)
    obj = await session.get(model, entity_id)
    if obj is None:
        raise NotFoundError(entity_table, entity_id)
    return obj


async def list_audit_log(
    session: AsyncSession,
    *,
    entity_table: str | None,
    entity_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog)
    if entity_table:
        stmt = stmt.where(AuditLog.entity_table == entity_table)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        await session.execute(
            stmt.order_by(AuditLog.occurred_at.desc()).limit(limit).offset(offset)
        )
    ).scalars()
    return list(rows), total


async def list_versions(
    session: AsyncSession, entity_table: str, entity_id: uuid.UUID
) -> list[RecordVersion]:
    stmt = (
        select(RecordVersion)
        .where(RecordVersion.entity_table == entity_table, RecordVersion.entity_id == entity_id)
        .order_by(RecordVersion.version)
    )
    return list((await session.execute(stmt)).scalars())


async def get_provenance(
    session: AsyncSession, entity_table: str, entity_id: uuid.UUID
) -> dict[str, Any]:
    obj = await get_entity(session, entity_table, entity_id)
    data_source = None
    import_batch = None
    if getattr(obj, "data_source_id", None) is not None:
        data_source = await session.get(DataSource, obj.data_source_id)
    if getattr(obj, "import_batch_id", None) is not None:
        import_batch = await session.get(ImportBatch, obj.import_batch_id)
    history = await list_versions(session, entity_table, entity_id)
    audit, _ = await list_audit_log(
        session, entity_table=entity_table, entity_id=entity_id, limit=200, offset=0
    )
    return {
        "entity_table": entity_table,
        "entity_id": entity_id,
        "data_source": data_source,
        "import_batch": import_batch,
        "source_record_id": getattr(obj, "source_record_id", None),
        "source_url": getattr(obj, "source_url", None),
        "retrieved_at": getattr(obj, "retrieved_at", None),
        "license": getattr(obj, "license", None),
        "current_version": getattr(obj, "version", 1),
        "history": history,
        "audit_trail": audit,
    }
