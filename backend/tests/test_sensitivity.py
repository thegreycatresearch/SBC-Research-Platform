from __future__ import annotations

import pytest

from sbc.core.sensitivity import (
    CoordinateSensitivity,
    coordinates_for_public,
    generalize_coordinates,
    grid_uncertainty_meters,
    validate_coordinates,
)

# A point in Sarawak, Borneo (illustrative only, not a real record).
LAT, LON = 1.5533, 110.3592


def test_generalization_snaps_to_cell_centre_and_is_deterministic() -> None:
    a = generalize_coordinates(LAT, LON, 0.1)
    b = generalize_coordinates(LAT + 0.02, LON - 0.03, 0.1)
    assert a == (1.55, 110.35)
    assert a == b, "points in the same cell must collapse to the same output"


def test_generalization_never_returns_the_exact_point() -> None:
    assert generalize_coordinates(LAT, LON, 0.1) != (LAT, LON)


def test_generalization_clamps_to_valid_ranges() -> None:
    lat, lon = generalize_coordinates(89.99, 179.99, 1.0)
    assert lat <= 90 and lon <= 180


def test_invalid_coordinates_raise() -> None:
    with pytest.raises(ValueError, match="latitude"):
        validate_coordinates(95, 0)
    with pytest.raises(ValueError, match="longitude"):
        validate_coordinates(0, 181)
    with pytest.raises(ValueError, match="positive"):
        generalize_coordinates(LAT, LON, 0)


def test_grid_uncertainty_scales_with_grid() -> None:
    assert grid_uncertainty_meters(LAT, 0.1) < grid_uncertainty_meters(LAT, 1.0)
    assert 7000 < grid_uncertainty_meters(LAT, 0.1) < 8000


def test_public_records_are_exact() -> None:
    pc = coordinates_for_public(LAT, LON, 30.0, CoordinateSensitivity.PUBLIC, 0.1)
    assert (pc.latitude, pc.longitude, pc.uncertainty_m) == (LAT, LON, 30.0)
    assert not pc.is_generalized and not pc.is_withheld


def test_generalized_records_lose_precision_and_gain_uncertainty() -> None:
    pc = coordinates_for_public(LAT, LON, 30.0, CoordinateSensitivity.GENERALIZED, 0.1)
    assert (pc.latitude, pc.longitude) == (1.55, 110.35)
    assert pc.is_generalized and not pc.is_withheld
    assert pc.uncertainty_m is not None and pc.uncertainty_m > 30.0


def test_generalized_keeps_larger_source_uncertainty() -> None:
    pc = coordinates_for_public(LAT, LON, 50_000.0, CoordinateSensitivity.GENERALIZED, 0.1)
    assert pc.uncertainty_m == 50_000.0


def test_restricted_records_are_withheld() -> None:
    pc = coordinates_for_public(LAT, LON, 30.0, CoordinateSensitivity.RESTRICTED, 0.1)
    assert pc.latitude is None and pc.longitude is None and pc.uncertainty_m is None
    assert pc.is_withheld


def test_authorized_callers_see_exact_coordinates() -> None:
    pc = coordinates_for_public(
        LAT, LON, 30.0, CoordinateSensitivity.RESTRICTED, 0.1, authorized=True
    )
    assert (pc.latitude, pc.longitude) == (LAT, LON)
    assert not pc.is_withheld


def test_missing_coordinates_pass_through() -> None:
    pc = coordinates_for_public(None, None, None, CoordinateSensitivity.RESTRICTED, 0.1)
    assert pc.latitude is None and not pc.is_withheld
