"""Genomics schema: biological samples and genetic resources.

These are the core entities on which the Genomics module (Prompt 06) builds
assemblies, genes, variants, BioProjects/BioSamples, etc.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import AccessionMixin, Base, Schema, ScientificRecordMixin
from sbc.models.enums import GeneticResourceType, SampleType, pg_enum
from sbc.models.geo import Location
from sbc.models.taxonomy import Taxon


class BiologicalSample(ScientificRecordMixin, AccessionMixin, Base):
    __tablename__ = "biological_samples"
    __table_args__ = (
        CheckConstraint(
            "collected_at IS NULL OR collected_at <= now() + interval '1 day'",
            name="collected_not_in_future",
        ),
        Index("ix_biological_samples_taxon", "taxon_id"),
        Index("ix_biological_samples_project", "project_id"),
        {"schema": Schema.GENOMICS},
    )
    __accession_prefix__ = AccessionPrefix.SAMPLE

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("geo.locations.id", ondelete="RESTRICT")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.research_projects.id", ondelete="SET NULL")
    )
    parent_sample_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("genomics.biological_samples.id", ondelete="RESTRICT"),
        comment="Derived samples (e.g. DNA extract from a tissue sample)",
    )
    sample_type: Mapped[SampleType] = mapped_column(
        pg_enum(SampleType, "sample_type"), nullable=False
    )
    field_number: Mapped[str | None] = mapped_column(String(128))
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_by: Mapped[str | None] = mapped_column(String(255))
    preservation_method: Mapped[str | None] = mapped_column(String(128))
    storage_location: Mapped[str | None] = mapped_column(String(255))
    individual_identifier: Mapped[str | None] = mapped_column(
        String(128), comment="Identifier for the individual animal, if known"
    )
    sex: Mapped[str | None] = mapped_column(String(32))
    description: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    taxon: Mapped[Taxon] = relationship()
    location: Mapped[Location | None] = relationship()
    parent_sample: Mapped[BiologicalSample | None] = relationship(remote_side="BiologicalSample.id")


class GeneticResource(ScientificRecordMixin, AccessionMixin, Base):
    """A named genetic resource (assembly, gene, marker, mitogenome, variant set, ...).

    Detailed per-type tables (assembly statistics, gene models, ...) are
    introduced by the Genomics module; this table provides the stable identity
    they attach to.
    """

    __tablename__ = "genetic_resources"
    __table_args__ = (
        Index("ix_genetic_resources_taxon_type", "taxon_id", "resource_type"),
        {"schema": Schema.GENOMICS},
    )
    __accession_prefix__ = AccessionPrefix.GENETIC_RESOURCE

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT"), nullable=False
    )
    sample_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("genomics.biological_samples.id", ondelete="SET NULL")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.research_projects.id", ondelete="SET NULL")
    )
    resource_type: Mapped[GeneticResourceType] = mapped_column(
        pg_enum(GeneticResourceType, "genetic_resource_type"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_externally_published: Mapped[bool] = mapped_column(
        nullable=False,
        server_default=text("true"),
        comment="True if obtained from a public database; false for internal SBC results",
    )
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    taxon: Mapped[Taxon] = relationship()
    sample: Mapped[BiologicalSample | None] = relationship()
