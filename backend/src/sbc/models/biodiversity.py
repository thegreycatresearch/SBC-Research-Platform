"""Biodiversity schema: occurrence records (Darwin Core aligned)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import AccessionMixin, Base, Schema, ScientificRecordMixin
from sbc.models.enums import (
    BasisOfRecord,
    EvidenceType,
    OccurrenceStatus,
    VerificationStatus,
    pg_enum,
)
from sbc.models.geo import Location
from sbc.models.taxonomy import Taxon


class Occurrence(ScientificRecordMixin, AccessionMixin, Base):
    """A documented occurrence of a taxon at a place and time.

    Column names follow Darwin Core terms where one exists. The record carries
    the taxon *as identified by the source*; re-identification is a new version.
    """

    __tablename__ = "occurrences"
    __table_args__ = (
        CheckConstraint(
            "event_date_end IS NULL OR event_date_start IS NULL OR "
            "event_date_end >= event_date_start",
            name="event_dates_ordered",
        ),
        CheckConstraint(
            "individual_count IS NULL OR individual_count >= 0", name="individual_count_nonneg"
        ),
        CheckConstraint(
            "event_date_start IS NULL OR event_date_start <= now() + interval '1 day'",
            name="event_not_in_future",
        ),
        Index("ix_occurrences_taxon_date", "taxon_id", "event_date_start"),
        Index("ix_occurrences_location", "location_id"),
        Index("ix_occurrences_project", "project_id"),
        Index("ix_occurrences_verification", "verification_status", "evidence_type"),
        Index(
            "ix_occurrences_catalog",
            "institution_code",
            "collection_code",
            "catalog_number",
        ),
        {"schema": Schema.BIODIVERSITY},
    )
    __accession_prefix__ = AccessionPrefix.OCCURRENCE

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("geo.locations.id", ondelete="RESTRICT")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.research_projects.id", ondelete="SET NULL")
    )
    sample_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("genomics.biological_samples.id", ondelete="SET NULL")
    )

    # Darwin Core
    occurrence_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, comment="dwc:occurrenceID from the source, if any"
    )
    basis_of_record: Mapped[BasisOfRecord] = mapped_column(
        pg_enum(BasisOfRecord, "basis_of_record"), nullable=False
    )
    scientific_name_verbatim: Mapped[str | None] = mapped_column(
        String(255), comment="dwc:scientificName exactly as given by the source"
    )
    event_date_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_date_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_date_verbatim: Mapped[str | None] = mapped_column(String(128))
    recorded_by: Mapped[str | None] = mapped_column(Text)
    identified_by: Mapped[str | None] = mapped_column(Text)
    date_identified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    institution_code: Mapped[str | None] = mapped_column(String(64))
    collection_code: Mapped[str | None] = mapped_column(String(64))
    catalog_number: Mapped[str | None] = mapped_column(String(128))
    individual_count: Mapped[int | None] = mapped_column(Integer)
    sex: Mapped[str | None] = mapped_column(String(32))
    life_stage: Mapped[str | None] = mapped_column(String(64))
    occurrence_status: Mapped[OccurrenceStatus] = mapped_column(
        pg_enum(OccurrenceStatus, "occurrence_status"),
        nullable=False,
        server_default=OccurrenceStatus.PRESENT.value,
    )
    occurrence_remarks: Mapped[str | None] = mapped_column(Text)
    associated_references: Mapped[str | None] = mapped_column(Text)
    associated_media: Mapped[str | None] = mapped_column(Text)

    # SBC quality & integrity
    evidence_type: Mapped[EvidenceType] = mapped_column(
        pg_enum(EvidenceType, "evidence_type"),
        nullable=False,
        server_default=EvidenceType.OBSERVED.value,
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        pg_enum(VerificationStatus, "verification_status"),
        nullable=False,
        server_default=VerificationStatus.UNVERIFIED.value,
    )
    verified_by: Mapped[str | None] = mapped_column(String(255))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality_flags: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
        comment="Results of validation checks (duplicates, coordinate issues, ...)",
    )
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    taxon: Mapped[Taxon] = relationship()
    location: Mapped[Location | None] = relationship()
