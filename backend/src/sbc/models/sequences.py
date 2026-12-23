"""Sequences schema: nucleotide/protein sequence records with pluggable storage.

Sequence *metadata* lives in PostgreSQL. Sequence *content* is stored inline
only when short (``INLINE_SEQUENCE_MAX_LENGTH``); larger sequences are stored
in files or object storage and referenced by URI + checksum. The repository
module (Prompt 07) adds parsers, exporters and storage drivers.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import AccessionMixin, Base, Schema, ScientificRecordMixin
from sbc.models.enums import MoleculeType, SequenceStorageBackend, pg_enum
from sbc.models.genomics import BiologicalSample, GeneticResource
from sbc.models.taxonomy import Taxon

INLINE_SEQUENCE_MAX_LENGTH = 100_000


class SequenceRecord(ScientificRecordMixin, AccessionMixin, Base):
    __tablename__ = "sequence_records"
    __table_args__ = (
        CheckConstraint("length_bp >= 0", name="length_nonneg"),
        CheckConstraint("sequence_version >= 1", name="version_positive"),
        CheckConstraint(
            "(storage_backend = 'inline' AND inline_sequence IS NOT NULL) OR "
            "(storage_backend <> 'inline' AND inline_sequence IS NULL)",
            name="inline_consistency",
        ),
        CheckConstraint(
            "storage_backend IN ('inline', 'external') OR storage_uri IS NOT NULL",
            name="external_storage_has_uri",
        ),
        CheckConstraint(
            f"inline_sequence IS NULL OR length(inline_sequence) <= {INLINE_SEQUENCE_MAX_LENGTH}",
            name="inline_max_length",
        ),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"),
        UniqueConstraint("accession", "sequence_version"),
        Index("ix_sequence_records_taxon_molecule", "taxon_id", "molecule_type"),
        Index("ix_sequence_records_sha256", "sha256"),
        {"schema": Schema.SEQUENCES},
    )
    __accession_prefix__ = AccessionPrefix.SEQUENCE

    taxon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("taxonomy.taxa.id", ondelete="RESTRICT"), nullable=False
    )
    sample_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("genomics.biological_samples.id", ondelete="SET NULL")
    )
    genetic_resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("genomics.genetic_resources.id", ondelete="SET NULL")
    )
    sequence_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
        comment="Version of the sequence content itself (like GenBank .1, .2)",
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    molecule_type: Mapped[MoleculeType] = mapped_column(
        pg_enum(MoleculeType, "molecule_type"), nullable=False
    )
    length_bp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="SHA-256 of the uppercase sequence string"
    )
    md5: Mapped[str | None] = mapped_column(String(32))
    gc_content: Mapped[float | None] = mapped_column()
    storage_backend: Mapped[SequenceStorageBackend] = mapped_column(
        pg_enum(SequenceStorageBackend, "sequence_storage_backend"), nullable=False
    )
    storage_uri: Mapped[str | None] = mapped_column(Text)
    inline_sequence: Mapped[str | None] = mapped_column(Text)
    gene_symbol: Mapped[str | None] = mapped_column(String(64), index=True)
    product: Mapped[str | None] = mapped_column(String(255))
    is_circular: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    taxon: Mapped[Taxon] = relationship()
    sample: Mapped[BiologicalSample | None] = relationship()
    genetic_resource: Mapped[GeneticResource | None] = relationship()
