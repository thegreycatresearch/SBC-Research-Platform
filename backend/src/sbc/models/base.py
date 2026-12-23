"""Declarative base, schema names and reusable column mixins.

Schema layout (PostgreSQL schemas, one per scientific module):

* ``core``        - data sources, datasets, external identifiers, accession sequences
* ``staging``     - raw imported payloads, kept verbatim and separate from normalized data
* ``audit``       - audit log and record versions
* ``taxonomy``    - taxa, names, organisms
* ``geo``         - geographic locations (PostGIS)
* ``biodiversity``- occurrence records
* ``genomics``    - biological samples, genetic resources
* ``sequences``   - sequence records and storage references
* ``literature``  - publications and links
* ``projects``    - research projects
* ``analysis``    - analytical results

New modules add a schema and their own models; the core schema is not modified.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, ForeignKey, Integer, MetaData, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from sbc.core.identifiers import AccessionPrefix


class Schema:
    CORE = "core"
    STAGING = "staging"
    AUDIT = "audit"
    TAXONOMY = "taxonomy"
    GEO = "geo"
    BIODIVERSITY = "biodiversity"
    GENOMICS = "genomics"
    SEQUENCES = "sequences"
    LITERATURE = "literature"
    PROJECTS = "projects"
    ANALYSIS = "analysis"

    ALL: ClassVar[tuple[str, ...]] = (
        CORE,
        STAGING,
        AUDIT,
        TAXONOMY,
        GEO,
        BIODIVERSITY,
        GENOMICS,
        SEQUENCES,
        LITERATURE,
        PROJECTS,
        ANALYSIS,
    )


NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Fetch server-generated values (accession, timestamps) with RETURNING on insert/update.
    __mapper_args__ = {"eager_defaults": True}

    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSONB,
        datetime: DateTime(timezone=True),
    }

    def __repr__(self) -> str:
        pk = getattr(self, "id", None)
        return f"<{type(self).__name__} id={pk}>"


class UUIDPrimaryKeyMixin:
    """UUID v4 primary key.

    Generated client-side so the identifier is known before flush (needed by
    the audit listener); ``gen_random_uuid()`` covers rows inserted via SQL.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=text("now()"),
        nullable=False,
    )


class AccessionMixin:
    """Adds a database-assigned ``SBC-<PREFIX>-NNNNNNNN`` accession."""

    __accession_prefix__: ClassVar[AccessionPrefix]

    @declared_attr
    def accession(cls) -> Mapped[str]:  # noqa: N805
        prefix = cls.__accession_prefix__.value
        return mapped_column(
            String(32),
            nullable=False,
            unique=True,
            server_default=text(f"core.next_accession('{prefix}'::text)"),
        )


class ProvenanceMixin:
    """Traceable origin of a scientific record.

    ``data_source_id`` is mandatory: a record cannot exist without saying
    where it came from (external authority, publication, or an internal SBC
    project registered as a data source).
    """

    @declared_attr
    def data_source_id(cls) -> Mapped[uuid.UUID]:  # noqa: N805
        return mapped_column(
            ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
        )

    @declared_attr
    def import_batch_id(cls) -> Mapped[uuid.UUID | None]:  # noqa: N805
        return mapped_column(
            ForeignKey("core.import_batches.id", ondelete="SET NULL"), nullable=True, index=True
        )

    @declared_attr
    def raw_record_id(cls) -> Mapped[uuid.UUID | None]:  # noqa: N805
        return mapped_column(
            ForeignKey("staging.raw_records.id", ondelete="SET NULL"), nullable=True
        )

    source_record_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="Identifier of this record in the source system"
    )
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When the record was obtained"
    )
    license: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provenance_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ScientificRecordMixin(UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    """Common shape of every normalized scientific entity.

    ``version`` is incremented on every update; the previous state is
    snapshotted in ``audit.record_versions`` and the change is logged in
    ``audit.audit_log`` by ``sbc.db.audit``.
    """

    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    __sbc_audited__: ClassVar[bool] = True
