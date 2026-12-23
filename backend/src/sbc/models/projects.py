"""Projects schema: research projects that generate or curate data."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import CheckConstraint, Date, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sbc.core.identifiers import AccessionPrefix
from sbc.models.base import AccessionMixin, Base, Schema, TimestampMixin, UUIDPrimaryKeyMixin
from sbc.models.enums import ProjectStatus, pg_enum


class ResearchProject(UUIDPrimaryKeyMixin, TimestampMixin, AccessionMixin, Base):
    __tablename__ = "research_projects"
    __table_args__ = (
        CheckConstraint("code = lower(code)", name="code_lowercase"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="dates_ordered",
        ),
        {"schema": Schema.PROJECTS},
    )
    __accession_prefix__ = AccessionPrefix.PROJECT
    __sbc_audited__ = True

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProjectStatus] = mapped_column(
        pg_enum(ProjectStatus, "project_status"),
        nullable=False,
        server_default=ProjectStatus.PLANNED.value,
    )
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    principal_investigator: Mapped[str | None] = mapped_column(String(255))
    institution: Mapped[str | None] = mapped_column(String(255))
    funding: Mapped[str | None] = mapped_column(Text)
    permits: Mapped[str | None] = mapped_column(
        Text, comment="Research/collection permit references"
    )
    data_license: Mapped[str | None] = mapped_column(String(128))
    homepage_url: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(nullable=False, server_default=text("1"))
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
