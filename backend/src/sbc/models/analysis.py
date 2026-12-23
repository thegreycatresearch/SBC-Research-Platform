"""Analysis schema: results of computational analyses and their inputs/outputs.

The Bioinformatics Analysis Engine (Prompt 08) adds job queues and tool
drivers; this table is the durable, reproducible record of what was run.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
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
from sbc.models.enums import AnalysisStatus, LinkRole, pg_enum


class AnalyticalResult(ScientificRecordMixin, AccessionMixin, Base):
    __tablename__ = "analytical_results"
    __table_args__ = (
        CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at",
            name="finished_after_started",
        ),
        CheckConstraint(
            "status <> 'succeeded' OR finished_at IS NOT NULL",
            name="succeeded_has_finished_at",
        ),
        Index("ix_analytical_results_project_status", "project_id", "status"),
        Index("ix_analytical_results_type", "analysis_type"),
        {"schema": Schema.ANALYSIS},
    )
    __accession_prefix__ = AccessionPrefix.ANALYTICAL_RESULT

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.research_projects.id", ondelete="SET NULL")
    )
    analysis_type: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="e.g. blast_search, alignment, phylogeny"
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[AnalysisStatus] = mapped_column(
        pg_enum(AnalysisStatus, "analysis_status"),
        nullable=False,
        server_default=AnalysisStatus.PENDING.value,
    )
    tool_name: Mapped[str | None] = mapped_column(String(128))
    tool_version: Mapped[str | None] = mapped_column(String(64))
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    input_checksums: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
        comment="{input_name: sha256} for every input file",
    )
    execution_environment: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    output_uri: Mapped[str | None] = mapped_column(Text)
    log_uri: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    executed_by: Mapped[str | None] = mapped_column(String(255))

    entity_links: Mapped[list[AnalysisEntityLink]] = relationship(
        back_populates="result", cascade="all, delete-orphan"
    )


class AnalysisEntityLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Which entities were inputs to / outputs of an analysis."""

    __tablename__ = "analysis_entity_links"
    __table_args__ = (
        Index("ix_analysis_entity_links_entity", "entity_table", "entity_id"),
        {"schema": Schema.ANALYSIS},
    )

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis.analytical_results.id", ondelete="CASCADE"), nullable=False
    )
    entity_table: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[LinkRole] = mapped_column(pg_enum(LinkRole, "link_role"), nullable=False)

    result: Mapped[AnalyticalResult] = relationship(back_populates="entity_links")
