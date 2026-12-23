"""Core schema: data sources, import batches, external datasets, external identifiers."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import (
    AccessionMixin,
    Base,
    Schema,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from sbc.models.enums import DataSourceType, ImportStatus, pg_enum


class DataSource(UUIDPrimaryKeyMixin, TimestampMixin, AccessionMixin, Base):
    """An authority or origin from which records are obtained (NCBI, GBIF, a paper, a project)."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint("code = lower(code)", name="code_lowercase"),
        CheckConstraint("code ~ '^[a-z0-9][a-z0-9_.-]{1,62}$'", name="code_format"),
        {"schema": Schema.CORE},
    )
    __accession_prefix__ = AccessionPrefix.DATA_SOURCE

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[DataSourceType] = mapped_column(
        pg_enum(DataSourceType, "data_source_type"), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)
    homepage_url: Mapped[str | None] = mapped_column(Text)
    api_url: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(128))
    citation: Mapped[str | None] = mapped_column(Text)
    contact: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    import_batches: Mapped[list[ImportBatch]] = relationship(back_populates="data_source")


class ImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One execution of an import/ingest process from a data source."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("record_count >= 0", name="record_count_nonneg"),
        CheckConstraint("error_count >= 0", name="error_count_nonneg"),
        CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at",
            name="finished_after_started",
        ),
        Index("ix_import_batches_source_started", "data_source_id", "started_at"),
        {"schema": Schema.CORE},
    )

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    importer: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="Dotted path / name of the importer implementation"
    )
    importer_version: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[ImportStatus] = mapped_column(
        pg_enum(ImportStatus, "import_status"),
        nullable=False,
        server_default=ImportStatus.PENDING.value,
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    source_snapshot_checksum: Mapped[str | None] = mapped_column(
        String(128), comment="Checksum of the source file/API payload, when applicable"
    )
    log: Mapped[str | None] = mapped_column(Text)
    initiated_by: Mapped[str | None] = mapped_column(String(255))

    data_source: Mapped[DataSource] = relationship(back_populates="import_batches")


class ExternalDataset(UUIDPrimaryKeyMixin, TimestampMixin, AccessionMixin, Base):
    """A named external dataset (e.g. a GBIF dataset, a WDPA release, a forest-cover product)."""

    __tablename__ = "external_datasets"
    __table_args__ = (
        UniqueConstraint("data_source_id", "external_key", "version"),
        {"schema": Schema.CORE},
    )
    __accession_prefix__ = AccessionPrefix.EXTERNAL_DATASET

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_key: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Dataset key/identifier at the source"
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    dataset_type: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(64), nullable=False, server_default="unversioned")
    doi: Mapped[str | None] = mapped_column(String(255))
    landing_url: Mapped[str | None] = mapped_column(Text)
    download_url: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(128))
    citation: Mapped[str | None] = mapped_column(Text)
    release_date: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checksum: Mapped[str | None] = mapped_column(String(128))
    spatial_resolution: Mapped[str | None] = mapped_column(String(64))
    temporal_coverage: Mapped[str | None] = mapped_column(String(128))
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    data_source: Mapped[DataSource] = relationship()


class ExternalIdentifier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Cross-reference from an SBC entity to an identifier issued by another authority.

    Polymorphic by ``entity_table`` / ``entity_id``; e.g. a taxon's NCBI TaxID,
    GBIF usage key and Catalogue of Life ID are three rows here.
    """

    __tablename__ = "external_identifiers"
    __table_args__ = (
        UniqueConstraint("entity_table", "entity_id", "data_source_id", "identifier_type"),
        Index(
            "ix_external_identifiers_lookup",
            "data_source_id",
            "identifier_type",
            "identifier_value",
        ),
        Index("ix_external_identifiers_entity", "entity_table", "entity_id"),
        {"schema": Schema.CORE},
    )

    entity_table: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="Qualified table name, e.g. taxonomy.taxa"
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    identifier_type: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="e.g. ncbi_taxid, gbif_key, doi, genbank_accession"
    )
    identifier_value: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    data_source: Mapped[DataSource] = relationship()
