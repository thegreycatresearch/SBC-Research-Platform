"""Taxonomy schema: taxa, names and organism profiles.

This is the *core* taxonomic structure that the Taxonomy module (roadmap
Prompt 02) extends with authority-specific classifications, change history and
import connectors. Nothing here is specific to one authority.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import (
    AccessionMixin,
    Base,
    Schema,
    ScientificRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from sbc.models.enums import (
    IUCNCategory,
    TaxonNameType,
    TaxonomicStatus,
    TaxonRank,
    pg_enum,
)


class Taxon(ScientificRecordMixin, AccessionMixin, Base):
    """A taxonomic concept at a given rank, as asserted by a given data source.

    Different authorities may disagree; each authority's concept is a separate
    row (with its own ``data_source_id``), cross-referenced through
    ``core.external_identifiers``. ``parent_id`` builds the hierarchy within one
    classification.
    """

    __tablename__ = "taxa"
    __table_args__ = (
        CheckConstraint("id <> parent_id", name="not_own_parent"),
        CheckConstraint(
            "(status = 'synonym' AND accepted_taxon_id IS NOT NULL) OR status <> 'synonym'",
            name="synonym_has_accepted",
        ),
        CheckConstraint("id <> accepted_taxon_id", name="not_own_synonym"),
        UniqueConstraint(
            "data_source_id",
            "scientific_name",
            "rank",
            "parent_id",
            # Root taxa have parent_id NULL; NULLs must not make duplicates distinct.
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_taxa_canonical_name_lower", func.lower(text("canonical_name"))),
        Index("ix_taxa_parent", "parent_id"),
        Index("ix_taxa_rank_status", "rank", "status"),
        {"schema": Schema.TAXONOMY},
    )
    __accession_prefix__ = AccessionPrefix.TAXON

    scientific_name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Full name incl. authorship if known"
    )
    canonical_name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Name without authorship, e.g. 'Catopuma badia'"
    )
    authorship: Mapped[str | None] = mapped_column(String(255))
    rank: Mapped[TaxonRank] = mapped_column(pg_enum(TaxonRank, "taxon_rank"), nullable=False)
    status: Mapped[TaxonomicStatus] = mapped_column(
        pg_enum(TaxonomicStatus, "taxonomic_status"),
        nullable=False,
        server_default=TaxonomicStatus.ACCEPTED.value,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT")
    )
    accepted_taxon_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT")
    )
    name_published_in_year: Mapped[int | None] = mapped_column(Integer)
    remarks: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    parent: Mapped[Taxon | None] = relationship(
        remote_side="Taxon.id", foreign_keys=[parent_id], back_populates="children"
    )
    children: Mapped[list[Taxon]] = relationship(foreign_keys=[parent_id], back_populates="parent")
    accepted_taxon: Mapped[Taxon | None] = relationship(
        remote_side="Taxon.id", foreign_keys=[accepted_taxon_id]
    )
    names: Mapped[list[TaxonName]] = relationship(
        back_populates="taxon", cascade="all, delete-orphan"
    )


class TaxonName(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Alternative names for a taxon: common names, synonyms, historical names."""

    __tablename__ = "taxon_names"
    __table_args__ = (
        UniqueConstraint("taxon_id", "name", "name_type", "language"),
        Index("ix_taxon_names_name_lower", func.lower(text("name"))),
        {"schema": Schema.TAXONOMY},
    )

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_type: Mapped[TaxonNameType] = mapped_column(
        pg_enum(TaxonNameType, "taxon_name_type"), nullable=False
    )
    language: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="und", comment="BCP-47 tag; 'und' if n/a"
    )
    is_preferred: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    source_record_id: Mapped[str | None] = mapped_column(String(255))

    taxon: Mapped[Taxon] = relationship(back_populates="names")


class Organism(ScientificRecordMixin, AccessionMixin, Base):
    """A curated SBC profile of an organism of interest (e.g. the Bornean bay cat).

    One organism points at the taxon SBC treats as its accepted concept; all
    other modules (occurrences, samples, genomes) hang off the taxon or the
    organism as appropriate.
    """

    __tablename__ = "organisms"
    __table_args__ = (
        UniqueConstraint("taxon_id"),
        {"schema": Schema.TAXONOMY},
    )
    __accession_prefix__ = AccessionPrefix.ORGANISM

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT"), nullable=False
    )
    preferred_common_name: Mapped[str | None] = mapped_column(String(255))
    summary: Mapped[str | None] = mapped_column(Text)
    iucn_category: Mapped[IUCNCategory | None] = mapped_column(
        pg_enum(IUCNCategory, "iucn_category")
    )
    iucn_assessment_year: Mapped[int | None] = mapped_column(Integer)
    is_focal_species: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    is_sensitive: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
        comment="If true, locations of this organism default to generalized/restricted",
    )
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    taxon: Mapped[Taxon] = relationship()
