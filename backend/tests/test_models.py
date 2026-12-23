from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.core.sensitivity import CoordinateSensitivity
from sbc.models import (
    Base,
    DataSource,
    Location,
    Occurrence,
    SequenceRecord,
    Taxon,
)
from sbc.models.enums import (
    BasisOfRecord,
    MoleculeType,
    SequenceStorageBackend,
    TaxonomicStatus,
    TaxonRank,
)
from tests.conftest import expect_integrity_error

pytestmark = pytest.mark.db


def _taxon(source: DataSource, name: str = "Catopuma badia", **kw) -> Taxon:
    defaults = dict(
        scientific_name=f"{name} (Gray, 1874)",
        canonical_name=name,
        authorship="(Gray, 1874)",
        rank=TaxonRank.SPECIES,
        data_source_id=source.id,
        source_record_id="demo",
    )
    defaults.update(kw)
    return Taxon(**defaults)


async def test_all_tables_exist_in_their_schemas(session: AsyncSession) -> None:
    rows = await session.execute(
        text(
            "SELECT table_schema || '.' || table_name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('public', 'pg_catalog', 'information_schema', "
            "'tiger', 'tiger_data', 'topology')"
        )
    )
    existing = set(rows.scalars())
    expected = {t.fullname for t in Base.metadata.sorted_tables}
    assert expected <= existing, expected - existing


async def test_accessions_are_assigned_by_database_and_monotonic(
    session: AsyncSession, data_source: DataSource
) -> None:
    assert data_source.accession.startswith("SBC-SRC-")
    t1, t2 = _taxon(data_source), _taxon(data_source, name="Catopuma temminckii")
    session.add_all([t1, t2])
    await session.flush()
    assert t1.accession.startswith("SBC-TAX-") and t2.accession.startswith("SBC-TAX-")
    assert int(t2.accession.split("-")[-1]) > int(t1.accession.split("-")[-1])
    assert t1.version == 1
    assert isinstance(t1.id, uuid.UUID)


async def test_scientific_records_require_provenance(session: AsyncSession) -> None:
    async with expect_integrity_error(session, "data_source_id"):
        session.add(Taxon(scientific_name="Felis", canonical_name="Felis", rank=TaxonRank.GENUS))
        await session.flush()


async def test_synonym_must_point_at_an_accepted_taxon(
    session: AsyncSession, data_source: DataSource
) -> None:
    async with expect_integrity_error(session, "synonym_has_accepted"):
        session.add(_taxon(data_source, name="Felis badia", status=TaxonomicStatus.SYNONYM))
        await session.flush()


async def test_taxon_hierarchy_and_synonym_resolution(
    session: AsyncSession, data_source: DataSource
) -> None:
    genus = _taxon(data_source, name="Catopuma", rank=TaxonRank.GENUS, authorship=None)
    session.add(genus)
    await session.flush()
    species = _taxon(data_source, parent_id=genus.id)
    session.add(species)
    await session.flush()
    synonym = _taxon(
        data_source,
        name="Felis badia",
        status=TaxonomicStatus.SYNONYM,
        accepted_taxon_id=species.id,
        parent_id=genus.id,
    )
    session.add(synonym)
    await session.flush()
    await session.refresh(species, ["parent"])
    assert species.parent is not None and species.parent.canonical_name == "Catopuma"
    resolved = await session.get(Taxon, synonym.accepted_taxon_id)
    assert resolved is not None and resolved.canonical_name == "Catopuma badia"


async def test_same_name_twice_from_same_source_is_rejected(
    session: AsyncSession, data_source: DataSource
) -> None:
    async with expect_integrity_error(session, "uq_taxa_data_source_id_scientific_name"):
        session.add_all([_taxon(data_source), _taxon(data_source)])
        await session.flush()


async def test_location_geometry_round_trips_through_postgis(
    session: AsyncSession, data_source: DataSource
) -> None:
    loc = Location(
        name="Demonstration locality",
        country_code="MY",
        geom="SRID=4326;POINT(110.3592 1.5533)",
        coordinate_uncertainty_m=100,
        data_source_id=data_source.id,
    )
    session.add(loc)
    await session.flush()
    assert loc.sensitivity is CoordinateSensitivity.GENERALIZED, "sensitive by default"
    lon, lat = (
        await session.execute(
            select(func.ST_X(Location.geom), func.ST_Y(Location.geom)).where(Location.id == loc.id)
        )
    ).one()
    assert (round(lon, 4), round(lat, 4)) == (110.3592, 1.5533)


async def test_location_rejects_bad_country_code_and_negative_uncertainty(
    session: AsyncSession, data_source: DataSource
) -> None:
    async with expect_integrity_error(session, "country_iso2"):
        session.add(Location(country_code="my", data_source_id=data_source.id))
        await session.flush()
    async with expect_integrity_error(session, "uncertainty_nonneg"):
        session.add(Location(coordinate_uncertainty_m=-1, data_source_id=data_source.id))
        await session.flush()


async def test_occurrence_dates_must_be_ordered(
    session: AsyncSession, data_source: DataSource
) -> None:
    taxon = _taxon(data_source)
    session.add(taxon)
    await session.flush()
    async with expect_integrity_error(session, "event_dates_ordered"):
        session.add(
            Occurrence(
                taxon_id=taxon.id,
                basis_of_record=BasisOfRecord.MACHINE_OBSERVATION,
                event_date_start="2020-05-02T00:00:00+00:00",
                event_date_end="2020-05-01T00:00:00+00:00",
                data_source_id=data_source.id,
            )
        )
        await session.flush()


async def test_sequence_storage_consistency_is_enforced(
    session: AsyncSession, data_source: DataSource
) -> None:
    taxon = _taxon(data_source)
    session.add(taxon)
    await session.flush()
    seq = "ATGCGTACGTTAGC"
    common = dict(
        taxon_id=taxon.id,
        title="Demonstration fragment",
        molecule_type=MoleculeType.MITOCHONDRIAL_DNA,
        length_bp=len(seq),
        sha256=hashlib.sha256(seq.encode()).hexdigest(),
        data_source_id=data_source.id,
    )
    async with expect_integrity_error(session, "inline_consistency"):
        session.add(SequenceRecord(storage_backend=SequenceStorageBackend.INLINE, **common))
        await session.flush()
    async with expect_integrity_error(session, "external_storage_has_uri"):
        session.add(SequenceRecord(storage_backend=SequenceStorageBackend.FILE, **common))
        await session.flush()
    ok = SequenceRecord(
        storage_backend=SequenceStorageBackend.INLINE, inline_sequence=seq, **common
    )
    session.add(ok)
    await session.flush()
    assert ok.accession.startswith("SBC-SEQ-")
