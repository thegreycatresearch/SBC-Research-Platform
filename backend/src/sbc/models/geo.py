"""Geo schema: geographic locations (PostGIS).

Exact geometry is stored in ``geom``; the ``sensitivity`` flag drives what the
API exposes (see ``sbc.core.sensitivity``). Spatial layers, protected areas
and environmental rasters are added by the Geospatial module (Prompt 04).
"""

from __future__ import annotations

from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import CheckConstraint, Float, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sbc.core.identifiers import AccessionPrefix
from sbc.core.sensitivity import CoordinateSensitivity
from sbc.models.base import AccessionMixin, Base, Schema, ScientificRecordMixin
from sbc.models.enums import pg_enum


class Location(ScientificRecordMixin, AccessionMixin, Base):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint(
            "coordinate_uncertainty_m IS NULL OR coordinate_uncertainty_m >= 0",
            name="uncertainty_nonneg",
        ),
        CheckConstraint(
            "elevation_m IS NULL OR (elevation_m BETWEEN -500 AND 9000)",
            name="elevation_plausible",
        ),
        CheckConstraint("country_code IS NULL OR country_code ~ '^[A-Z]{2}$'", name="country_iso2"),
        Index("ix_locations_geom", "geom", postgresql_using="gist"),
        Index("ix_locations_country_region", "country_code", "state_province"),
        {"schema": Schema.GEO},
    )
    __accession_prefix__ = AccessionPrefix.LOCATION

    name: Mapped[str | None] = mapped_column(String(255))
    locality: Mapped[str | None] = mapped_column(
        Text, comment="Darwin Core 'locality': free-text place description"
    )
    country_code: Mapped[str | None] = mapped_column(String(2), comment="ISO 3166-1 alpha-2")
    state_province: Mapped[str | None] = mapped_column(String(128))
    geom: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
        comment="Exact position (WGS84). Never exposed directly for sensitive records",
    )
    coordinate_uncertainty_m: Mapped[float | None] = mapped_column(Float)
    elevation_m: Mapped[float | None] = mapped_column(Float)
    geodetic_datum: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="EPSG:4326"
    )
    georeference_protocol: Mapped[str | None] = mapped_column(Text)
    sensitivity: Mapped[CoordinateSensitivity] = mapped_column(
        pg_enum(CoordinateSensitivity, "coordinate_sensitivity"),
        nullable=False,
        server_default=CoordinateSensitivity.GENERALIZED.value,
        comment="Defaults to generalized: exposing exact coordinates is an explicit decision",
    )
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
