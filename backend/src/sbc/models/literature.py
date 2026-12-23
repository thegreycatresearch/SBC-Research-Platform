"""Literature schema: publications and their links to other entities."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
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
from sbc.models.enums import LinkRole, PublicationType, pg_enum


class Publication(ScientificRecordMixin, AccessionMixin, Base):
    __tablename__ = "publications"
    __table_args__ = (
        CheckConstraint("doi IS NULL OR doi = lower(doi)", name="doi_lowercase"),
        CheckConstraint("doi IS NULL OR doi ~ '^10\\.[0-9]{4,9}/\\S+$'", name="doi_format"),
        CheckConstraint("pmid IS NULL OR pmid ~ '^[0-9]+$'", name="pmid_numeric"),
        CheckConstraint(
            "publication_year IS NULL OR publication_year BETWEEN 1500 AND 2100",
            name="year_plausible",
        ),
        Index("ix_publications_doi", "doi", unique=True, postgresql_where=text("doi IS NOT NULL")),
        Index(
            "ix_publications_pmid", "pmid", unique=True, postgresql_where=text("pmid IS NOT NULL")
        ),
        Index("ix_publications_title_lower", func.lower(text("title"))),
        Index("ix_publications_year", "publication_year"),
        {"schema": Schema.LITERATURE},
    )
    __accession_prefix__ = AccessionPrefix.PUBLICATION

    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str | None] = mapped_column(Text)
    publication_type: Mapped[PublicationType] = mapped_column(
        pg_enum(PublicationType, "publication_type"),
        nullable=False,
        server_default=PublicationType.JOURNAL_ARTICLE.value,
    )
    doi: Mapped[str | None] = mapped_column(String(255))
    pmid: Mapped[str | None] = mapped_column(String(16))
    pmcid: Mapped[str | None] = mapped_column(String(16))
    authors: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
        comment="[{family, given, orcid?, affiliations?: []}] in author order",
    )
    journal: Mapped[str | None] = mapped_column(String(255))
    journal_issn: Mapped[str | None] = mapped_column(String(16))
    volume: Mapped[str | None] = mapped_column(String(32))
    issue: Mapped[str | None] = mapped_column(String(32))
    pages: Mapped[str | None] = mapped_column(String(64))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    publication_date: Mapped[date | None] = mapped_column(Date)
    publisher: Mapped[str | None] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(16))
    keywords: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    url: Mapped[str | None] = mapped_column(Text)
    open_access: Mapped[bool | None] = mapped_column()
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    links: Mapped[list[PublicationLink]] = relationship(
        back_populates="publication", cascade="all, delete-orphan"
    )


class PublicationLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Association between a publication and any other entity (taxon, sequence, occurrence...)."""

    __tablename__ = "publication_links"
    __table_args__ = (
        UniqueConstraint("publication_id", "entity_table", "entity_id", "role"),
        Index("ix_publication_links_entity", "entity_table", "entity_id"),
        {"schema": Schema.LITERATURE},
    )

    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("literature.publications.id", ondelete="CASCADE"), nullable=False
    )
    entity_table: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[LinkRole] = mapped_column(
        pg_enum(LinkRole, "link_role"), nullable=False, server_default=LinkRole.DESCRIBES.value
    )
    notes: Mapped[str | None] = mapped_column(Text)

    publication: Mapped[Publication] = relationship(back_populates="links")
