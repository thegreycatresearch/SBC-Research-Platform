from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.core import context
from sbc.models import AuditLog, DataSource, RecordVersion, Taxon
from sbc.models.enums import AuditAction, TaxonRank

pytestmark = pytest.mark.db


async def _audit_rows(session: AsyncSession, taxon: Taxon) -> list[AuditLog]:
    rows = await session.execute(
        select(AuditLog)
        .where(AuditLog.entity_table == "taxonomy.taxa", AuditLog.entity_id == taxon.id)
        .order_by(AuditLog.occurred_at, AuditLog.action)
    )
    return list(rows.scalars())


async def _versions(session: AsyncSession, taxon: Taxon) -> list[RecordVersion]:
    rows = await session.execute(
        select(RecordVersion)
        .where(RecordVersion.entity_table == "taxonomy.taxa", RecordVersion.entity_id == taxon.id)
        .order_by(RecordVersion.version)
    )
    return list(rows.scalars())


async def test_insert_update_delete_are_audited_with_request_context(
    session: AsyncSession, data_source: DataSource
) -> None:
    with context.request_context(actor="curator@example.org", change_reason="demo") as rid:
        taxon = Taxon(
            scientific_name="Catopuma badia (Gray, 1874)",
            canonical_name="Catopuma badia",
            rank=TaxonRank.SPECIES,
            data_source_id=data_source.id,
        )
        session.add(taxon)
        await session.flush()

        rows = await _audit_rows(session, taxon)
        assert [r.action for r in rows] == [AuditAction.INSERT]
        assert rows[0].actor == "curator@example.org"
        assert rows[0].request_id == rid
        assert rows[0].reason == "demo"
        assert rows[0].changes["canonical_name"] == "Catopuma badia"
        assert await _versions(session, taxon) == [], "v1 lives in the main table"

        taxon.authorship = "(Gray, 1874)"
        taxon.remarks = "Authorship added"
        await session.flush()

        assert taxon.version == 2
        rows = await _audit_rows(session, taxon)
        update = next(r for r in rows if r.action is AuditAction.UPDATE)
        assert update.changes["authorship"] == {"old": None, "new": "(Gray, 1874)"}
        assert update.changes["version"] == {"old": 1, "new": 2}
        assert "canonical_name" not in update.changes, "unchanged columns are not in the diff"

        versions = await _versions(session, taxon)
        assert [v.version for v in versions] == [1]
        assert versions[0].snapshot["authorship"] is None
        assert versions[0].valid_to is not None

        await session.delete(taxon)
        await session.flush()

        rows = await _audit_rows(session, taxon)
        assert {r.action for r in rows} == {
            AuditAction.INSERT,
            AuditAction.UPDATE,
            AuditAction.DELETE,
        }
        versions = await _versions(session, taxon)
        assert [v.version for v in versions] == [1, 2]
        assert versions[1].snapshot["authorship"] == "(Gray, 1874)"


async def test_noop_updates_do_not_create_versions(
    session: AsyncSession, data_source: DataSource
) -> None:
    taxon = Taxon(
        scientific_name="Felis",
        canonical_name="Felis",
        rank=TaxonRank.GENUS,
        data_source_id=data_source.id,
    )
    session.add(taxon)
    await session.flush()
    taxon.canonical_name = "Felis"  # same value
    await session.flush()
    assert taxon.version == 1
    assert await _versions(session, taxon) == []


async def test_non_scientific_tables_are_not_audited(
    session: AsyncSession, data_source: DataSource
) -> None:
    rows = await session.execute(
        select(AuditLog).where(
            AuditLog.entity_table == "core.data_sources", AuditLog.entity_id == data_source.id
        )
    )
    assert rows.scalars().all() == []
