"""Staging schema: raw imported payloads kept verbatim, separate from normalized records."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sbc.models.base import Base, Schema, TimestampMixin, UUIDPrimaryKeyMixin
from sbc.models.core import DataSource, ImportBatch
from sbc.models.enums import RawRecordStatus, pg_enum


class RawRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The unmodified payload of one record as received from a source.

    Normalized rows reference the raw record they were derived from
    (``raw_record_id`` on ``ProvenanceMixin``) so any normalized value can be
    traced back to the exact bytes that produced it.
    """

    __tablename__ = "raw_records"
    __table_args__ = (
        UniqueConstraint("import_batch_id", "source_record_id", "payload_sha256"),
        Index("ix_raw_records_source_lookup", "data_source_id", "record_type", "source_record_id"),
        Index("ix_raw_records_normalized", "normalized_table", "normalized_id"),
        {"schema": Schema.STAGING},
    )

    import_batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    record_type: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="Source-specific record kind, e.g. gbif_occurrence"
    )
    source_record_id: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="application/json"
    )
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[RawRecordStatus] = mapped_column(
        pg_enum(RawRecordStatus, "raw_record_status"),
        nullable=False,
        server_default=RawRecordStatus.RECEIVED.value,
    )
    normalized_table: Mapped[str | None] = mapped_column(String(128))
    normalized_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    import_batch: Mapped[ImportBatch] = relationship()
    data_source: Mapped[DataSource] = relationship()
