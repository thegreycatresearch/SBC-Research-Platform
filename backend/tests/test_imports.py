from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.models import DataSource, Taxon
from sbc.models.enums import ImportStatus, RawRecordStatus, TaxonRank
from sbc.services import imports as svc
from tests.conftest import expect_integrity_error

pytestmark = pytest.mark.db


async def test_import_lifecycle_keeps_raw_payload_separate_from_normalized_record(
    session: AsyncSession, data_source: DataSource
) -> None:
    batch = await svc.start_import_batch(
        session, data_source, importer="tests.demo", parameters={"query": "Catopuma badia"}
    )
    assert batch.status is ImportStatus.RUNNING and batch.started_at is not None

    payload = {"taxid": "61452", "scientificName": "Catopuma badia", "rank": "species"}
    raw = await svc.stage_raw_record(
        session, batch, record_type="demo_taxon", payload=payload, source_record_id="61452"
    )
    assert raw.status is RawRecordStatus.RECEIVED
    assert raw.payload == payload
    assert raw.payload_sha256 == svc.payload_sha256(payload)
    assert svc.payload_sha256({"b": 1, "a": 2}) == svc.payload_sha256({"a": 2, "b": 1})

    taxon = Taxon(
        scientific_name=payload["scientificName"],
        canonical_name=payload["scientificName"],
        rank=TaxonRank.SPECIES,
        data_source_id=data_source.id,
        import_batch_id=batch.id,
        raw_record_id=raw.id,
        source_record_id=payload["taxid"],
    )
    session.add(taxon)
    await session.flush()
    await svc.mark_raw_normalized(
        session, raw, normalized_table="taxonomy.taxa", normalized_id=taxon.id
    )
    assert raw.status is RawRecordStatus.NORMALIZED and raw.normalized_id == taxon.id

    done = await svc.finish_import_batch(session, batch, record_count=1)
    assert done.status is ImportStatus.COMPLETED and done.finished_at >= done.started_at


async def test_duplicate_payload_in_same_batch_is_rejected(
    session: AsyncSession, data_source: DataSource
) -> None:
    batch = await svc.start_import_batch(session, data_source, importer="tests.demo")
    payload = {"id": "1"}
    await svc.stage_raw_record(
        session, batch, record_type="x", payload=payload, source_record_id="1"
    )
    async with expect_integrity_error(session, "uq_raw_records"):
        await svc.stage_raw_record(
            session, batch, record_type="x", payload=payload, source_record_id="1"
        )


async def test_finish_with_errors_sets_status(
    session: AsyncSession, data_source: DataSource
) -> None:
    batch = await svc.start_import_batch(session, data_source, importer="tests.demo")
    done = await svc.finish_import_batch(session, batch, record_count=3, error_count=1)
    assert done.status is ImportStatus.COMPLETED_WITH_ERRORS
    failed = await svc.finish_import_batch(session, batch, record_count=0, failed=True)
    assert failed.status is ImportStatus.FAILED
