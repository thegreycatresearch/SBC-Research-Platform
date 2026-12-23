"""Protection of sensitive wildlife coordinates.

Exact coordinates of threatened species (Catopuma badia is IUCN Endangered)
are stored in the database but must never leave the platform through public
interfaces. Each ``geo.locations`` row carries a ``sensitivity`` level; the
functions here implement the policy applied when serializing coordinates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum


class CoordinateSensitivity(StrEnum):
    """How precisely a location may be exposed."""

    PUBLIC = "public"  # exact coordinates may be exposed
    GENERALIZED = "generalized"  # expose only a coarse grid cell centre
    RESTRICTED = "restricted"  # coordinates withheld entirely from public views


@dataclass(frozen=True, slots=True)
class PublicCoordinates:
    latitude: float | None
    longitude: float | None
    uncertainty_m: float | None
    is_generalized: bool
    is_withheld: bool


def validate_coordinates(latitude: float, longitude: float) -> None:
    if not (-90.0 <= latitude <= 90.0):
        msg = f"latitude {latitude} out of range [-90, 90]"
        raise ValueError(msg)
    if not (-180.0 <= longitude <= 180.0):
        msg = f"longitude {longitude} out of range [-180, 180]"
        raise ValueError(msg)


def generalize_coordinates(
    latitude: float, longitude: float, grid_degrees: float
) -> tuple[float, float]:
    """Snap a coordinate to the centre of its grid cell.

    The result is deterministic, so repeated requests cannot be averaged to
    recover the original point, and all records in a cell collapse together.
    """
    if grid_degrees <= 0:
        msg = "grid_degrees must be positive"
        raise ValueError(msg)
    validate_coordinates(latitude, longitude)
    lat = (math.floor(latitude / grid_degrees) + 0.5) * grid_degrees
    lon = (math.floor(longitude / grid_degrees) + 0.5) * grid_degrees
    lat = max(-90.0, min(90.0, lat))
    lon = max(-180.0, min(180.0, lon))
    decimals = max(0, -math.floor(math.log10(grid_degrees))) + 1
    return round(lat, decimals), round(lon, decimals)


def grid_uncertainty_meters(latitude: float, grid_degrees: float) -> float:
    """Approximate radius (m) of a grid cell, reported as coordinate uncertainty."""
    meters_per_degree_lat = 111_320.0
    half_lat = grid_degrees / 2 * meters_per_degree_lat
    half_lon = grid_degrees / 2 * meters_per_degree_lat * math.cos(math.radians(latitude))
    return round(math.hypot(half_lat, half_lon), 1)


def coordinates_for_public(
    latitude: float | None,
    longitude: float | None,
    uncertainty_m: float | None,
    sensitivity: CoordinateSensitivity,
    grid_degrees: float,
    *,
    authorized: bool = False,
) -> PublicCoordinates:
    """Apply the sensitivity policy to a coordinate pair.

    ``authorized`` must only be ``True`` for callers that have been verified
    to hold the right to see exact coordinates (future RBAC layer).
    """
    if latitude is None or longitude is None:
        return PublicCoordinates(None, None, uncertainty_m, False, False)
    if authorized or sensitivity is CoordinateSensitivity.PUBLIC:
        return PublicCoordinates(latitude, longitude, uncertainty_m, False, False)
    if sensitivity is CoordinateSensitivity.RESTRICTED:
        return PublicCoordinates(None, None, None, False, True)
    lat, lon = generalize_coordinates(latitude, longitude, grid_degrees)
    unc = grid_uncertainty_meters(latitude, grid_degrees)
    if uncertainty_m is not None:
        unc = max(unc, uncertainty_m)
    return PublicCoordinates(lat, lon, unc, True, False)
