"""Import batch lookups and lifecycle helpers used by importers."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.core.exceptions import NotFoundError
from sbc.models.core import DataSource, ImportBatch
from sbc.models.enums import ImportStatus, RawRecordStatus
from sbc.models.staging import RawRecord


async def list_import_batches(
    session: AsyncSession,
    *,
    data_source_id: uuid.UUID | None,
    status: ImportStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[ImportBatch], int]:
    stmt = select(ImportBatch)
    if data_source_id:
        stmt = stmt.where(ImportBatch.data_source_id == data_source_id)
    if status:
        stmt = stmt.where(ImportBatch.status == status)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        await session.execute(
            stmt.order_by(ImportBatch.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars()
    return list(rows), total


async def get_import_batch(session: AsyncSession, batch_id: uuid.UUID) -> ImportBatch:
    batch = await session.get(ImportBatch, batch_id)
    if batch is None:
        raise NotFoundError("ImportBatch", batch_id)
    return batch


async def start_import_batch(
    session: AsyncSession,
    data_source: DataSource,
    *,
    importer: str,
    importer_version: str | None = None,
    parameters: dict[str, Any] | None = None,
    initiated_by: str | None = None,
) -> ImportBatch:
    batch = ImportBatch(
        data_source_id=data_source.id,
        importer=importer,
        importer_version=importer_version,
        parameters=parameters or {},
        status=ImportStatus.RUNNING,
        started_at=datetime.now(UTC),
        initiated_by=initiated_by,
    )
    session.add(batch)
    await session.flush()
    return batch


def payload_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def stage_raw_record(
    session: AsyncSession,
    batch: ImportBatch,
    *,
    record_type: str,
    payload: dict[str, Any],
    source_record_id: str | None,
    retrieved_at: datetime | None = None,
) -> RawRecord:
    """Store a source payload verbatim before any normalization happens."""
    raw = RawRecord(
        import_batch_id=batch.id,
        data_source_id=batch.data_source_id,
        record_type=record_type,
        source_record_id=source_record_id,
        payload=payload,
        payload_sha256=payload_sha256(payload),
        retrieved_at=retrieved_at or datetime.now(UTC),
    )
    session.add(raw)
    await session.flush()
    return raw


async def mark_raw_normalized(
    session: AsyncSession, raw: RawRecord, *, normalized_table: str, normalized_id: uuid.UUID
) -> None:
    raw.status = RawRecordStatus.NORMALIZED
    raw.normalized_table = normalized_table
    raw.normalized_id = normalized_id
    raw.processed_at = datetime.now(UTC)
    await session.flush()


async def finish_import_batch(
    session: AsyncSession,
    batch: ImportBatch,
    *,
    record_count: int,
    error_count: int = 0,
    log: str | None = None,
    failed: bool = False,
) -> ImportBatch:
    batch.record_count = record_count
    batch.error_count = error_count
    batch.log = log
    batch.finished_at = datetime.now(UTC)
    if failed:
        batch.status = ImportStatus.FAILED
    elif error_count:
        batch.status = ImportStatus.COMPLETED_WITH_ERRORS
    else:
        batch.status = ImportStatus.COMPLETED
    await session.flush()
    return batch
