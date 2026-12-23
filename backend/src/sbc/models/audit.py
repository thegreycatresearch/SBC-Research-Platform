"""Audit schema: change log and full record version history."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from sbc.models.base import Base, Schema, UUIDPrimaryKeyMixin
from sbc.models.enums import AuditAction, pg_enum


class AuditLog(UUIDPrimaryKeyMixin, Base):
    """One row per insert/update/delete of an audited entity.

    ``changes`` holds ``{column: {"old": ..., "new": ...}}`` for updates, the
    full new state for inserts and the full old state for deletes.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity_table", "entity_id", "occurred_at"),
        Index("ix_audit_log_occurred_at", "occurred_at"),
        {"schema": Schema.AUDIT},
    )

    entity_table: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    action: Mapped[AuditAction] = mapped_column(
        pg_enum(AuditAction, "audit_action"), nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    actor: Mapped[str | None] = mapped_column(
        String(255), comment="User/service principal; null for anonymous or system actions"
    )
    request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    changes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)


class RecordVersion(UUIDPrimaryKeyMixin, Base):
    """Snapshot of an audited entity *before* each update or delete, plus the initial insert."""

    __tablename__ = "record_versions"
    __table_args__ = (
        UniqueConstraint("entity_table", "entity_id", "version"),
        {"schema": Schema.AUDIT},
    )

    entity_table: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actor: Mapped[str | None] = mapped_column(String(255))
    request_id: Mapped[str | None] = mapped_column(String(64))
