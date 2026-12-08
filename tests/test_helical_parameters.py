"""CAD-free contracts for the reusable external helical generator."""
from __future__ import annotations

import math

import pytest

from fastener_studio.geometry.errors import GeometryError
from fastener_studio.geometry.helical import (
    ConstructionParameters,
    ConstructionStrategy,
    HelicalParameterError,
    HelicalThreadParameters,
    resolve_profile,
)


def test_profile_matches_accepted_contract():
    p = HelicalThreadParameters(6.0, 1.0, 20.0)
    profile = resolve_profile(p)
    h = math.sqrt(3.0) / 2.0
    assert profile.fundamental_height_mm == pytest.approx(h)
    assert profile.pitch_diameter_mm == pytest.approx(6.0 - 3.0 * h / 4.0)
    assert profile.root_diameter_mm == pytest.approx(6.0 - 17.0 * h / 12.0)
    assert profile.crest_width_mm == pytest.approx(0.125)
    assert profile.root_width_mm == pytest.approx(1.0 / 6.0)
    assert profile.flank_width_mm == pytest.approx(17.0 / 48.0)
    assert profile.radial_depth_mm == pytest.approx(17.0 * h / 24.0)
    assert profile.expected_volume_mm3 == pytest.approx(454.56224360259125)


def test_profile_preserves_pitch_diameter_thickness():
    p = HelicalThreadParameters(6.0, 1.0, 20.0)
    profile = resolve_profile(p)
    # At the pitch radius the two flank crossings of one ridge are P/2 apart.
    assert profile.crest_width_mm + 2.0 * (
        (profile.major_radius_mm - profile.pitch_radius_mm)
        * math.tan(math.radians(profile.included_flank_angle_deg / 2.0))
    ) == pytest.approx(0.5)
    assert profile.pitch_radius_mm == pytest.approx(profile.pitch_diameter_mm / 2.0)


@pytest.mark.parametrize(
    "args",
    [
        (float("nan"), 1.0, 20.0),
        (6.0, float("inf"), 20.0),
        (0.0, 1.0, 20.0),
        (6.0, 0.0, 20.0),
        (6.0, 1.0, 0.0),
        (6.0, 20.0, 20.0),
        (6.0, 1.0, 0.5),
    ],
)
def test_invalid_parameters_rejected(args):
    with pytest.raises(HelicalParameterError):
        HelicalThreadParameters(*args)


def test_unknown_strategy_rejected_and_string_coerced():
    with pytest.raises(HelicalParameterError):
        HelicalThreadParameters(6.0, 1.0, 20.0, strategy="unknown")  # type: ignore[arg-type]
    p = HelicalThreadParameters(6.0, 1.0, 20.0, strategy="e5")  # type: ignore[arg-type]
    assert p.strategy is ConstructionStrategy.E5


def test_construction_settings_and_unsupported_degree():
    params = ConstructionParameters()
    assert params.root_overlap_mm == 0.002
    assert params.root_core_offset_mm == 0.002
    assert params.station_density == 12
    with pytest.raises(HelicalParameterError):
        ConstructionParameters(root_overlap_mm=0.02)
    with pytest.raises(HelicalParameterError):
        ConstructionParameters(surface_degree=2)
    with pytest.raises(HelicalParameterError):
        ConstructionParameters(station_density=0)


def test_global_error_is_a_geometry_error():
    with pytest.raises(GeometryError):
        HelicalThreadParameters(6.0, 1.0, 20.0, strategy="bad")  # type: ignore[arg-type]
