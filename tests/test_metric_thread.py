"""Non-CAD tests for shared basic metric-thread mathematics."""

from __future__ import annotations

import math

import pytest

from fastener_studio.domain.metric_thread import (
    external_basic_profile,
    internal_basic_profile,
    metric_thread_dimensions,
    rounded_root_geometry,
)

CASES = [
    (4.0, 0.7),
    (5.0, 0.8),
    (6.0, 1.0),
    (8.0, 1.25),
    (10.0, 1.5),
    (10.0, 1.25),
    (12.0, 1.75),
]


@pytest.mark.parametrize(("diameter", "pitch"), CASES)
def test_basic_metric_dimensions(diameter: float, pitch: float) -> None:
    dims = metric_thread_dimensions(diameter, pitch)
    h = math.sqrt(3.0) * pitch / 2.0
    assert dims.fundamental_height_mm == pytest.approx(h)
    assert dims.basic_pitch_diameter_mm == pytest.approx(diameter - 3 * h / 4)
    assert dims.internal_minor_diameter_mm == pytest.approx(diameter - 5 * h / 4)
    assert dims.external_basic_minor_diameter_mm == pytest.approx(diameter - 5 * h / 4)
    assert dims.external_design_minor_diameter_mm == pytest.approx(diameter - 17 * h / 12)
    assert diameter > dims.basic_pitch_diameter_mm > dims.internal_minor_diameter_mm > dims.external_design_minor_diameter_mm > 0


@pytest.mark.parametrize(("diameter", "pitch"), CASES)
def test_basic_profile_widths_and_complementarity(diameter: float, pitch: float) -> None:
    internal = internal_basic_profile(diameter, pitch)
    external = external_basic_profile(diameter, pitch)
    assert internal.axial_width_sum_mm == pytest.approx(pitch)
    assert external.axial_width_sum_mm == pytest.approx(pitch)
    assert internal.included_flank_angle_deg == 60.0
    assert external.included_flank_angle_deg == 60.0
    assert internal.flank_axial_mm == pytest.approx(external.flank_axial_mm)
    assert internal.radial_depth_mm == pytest.approx(external.radial_depth_mm)
    assert internal.crest_width_mm == pytest.approx(external.root_width_mm)
    assert internal.root_width_mm == pytest.approx(external.crest_width_mm)
    assert internal.crest_diameter_mm == pytest.approx(external.root_diameter_mm)
    assert internal.root_diameter_mm == pytest.approx(diameter)
    assert external.crest_diameter_mm == pytest.approx(diameter)
    assert external.root_diameter_mm > 0


def test_invalid_thread_inputs_are_rejected() -> None:
    for diameter, pitch in ((0.0, 1.0), (6.0, 0.0), (-1.0, 1.0), (math.nan, 1.0), (math.inf, 1.0), (1.0, 10.0)):
        with pytest.raises(ValueError):
            metric_thread_dimensions(diameter, pitch)


def test_rounded_root_candidate_is_tangent_to_60_degree_flanks() -> None:
    dimensions = metric_thread_dimensions(6.0, 1.0)
    root = rounded_root_geometry(6.0, 1.0)
    assert root.radius_mm == pytest.approx(dimensions.fundamental_height_mm / 6.0)
    assert root.centre_radius_mm == pytest.approx(dimensions.external_design_minor_diameter_mm / 2.0 + root.radius_mm)
    assert root.tangent_radius_mm == pytest.approx(root.centre_radius_mm - root.radius_mm * math.cos(math.radians(60.0)))
    assert root.tangent_slope == pytest.approx(math.sqrt(3.0))
    assert root.tangent_half_axial_mm == pytest.approx(root.radius_mm * math.sin(math.radians(60.0)))
    assert root.root_axial_width_mm == pytest.approx(2.0 * root.tangent_half_axial_mm)
