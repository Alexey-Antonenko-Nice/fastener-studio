"""CAD-free tests for the reusable internal helical-thread contracts."""
from __future__ import annotations

import math

import pytest

from fastener_studio.geometry.errors import GeometryError
from fastener_studio.geometry.helical.internal_parameters import (
    CylindricalInternalSpecimenParameters,
    InternalConstructionParameters,
    InternalHelicalParameterError,
    InternalThreadParameters,
    canonical_phase_correction_deg,
    resolve_internal_profile,
    root_center_phase_before_normalization_deg,
)


def test_internal_profile_matches_independent_formulas():
    profile = resolve_internal_profile(InternalThreadParameters(6.0, 1.0, 5.0))
    h = math.sqrt(3.0) / 2.0
    assert profile.fundamental_height_mm == pytest.approx(h)
    assert profile.pitch_diameter_mm == pytest.approx(6.0 - 3.0 * h / 4.0)
    assert profile.internal_minor_diameter_mm == pytest.approx(6.0 - 5.0 * h / 4.0)
    assert profile.major_radius_mm == pytest.approx(3.0)
    assert profile.minor_radius_mm == pytest.approx((6.0 - 5.0 * h / 4.0) / 2.0)
    assert profile.radial_depth_mm == pytest.approx(5.0 * h / 8.0)
    assert profile.crest_width_mm == pytest.approx(0.25)
    assert profile.root_width_mm == pytest.approx(0.125)
    assert profile.flank_width_mm == pytest.approx(0.3125)
    assert profile.width_sum_mm == pytest.approx(1.0)
    assert profile.theoretical_pitch_line_thickness_mm == pytest.approx(0.5)


def test_internal_profile_is_not_external_design_profile():
    profile = resolve_internal_profile(InternalThreadParameters(6.0, 1.0, 5.0))
    h = math.sqrt(3.0) / 2.0
    external_design_minor = 6.0 - 17.0 * h / 12.0
    assert profile.internal_minor_diameter_mm != pytest.approx(external_design_minor)
    assert profile.crest_width_mm != pytest.approx(1.0 / 6.0)


def test_expected_cavity_and_material_volumes():
    profile = resolve_internal_profile(InternalThreadParameters(6.0, 1.0, 5.0))
    assert profile.expected_cavity_volume_mm3 == pytest.approx(114.78602024039681)
    assert profile.expected_material_volume_mm3(10.0) == pytest.approx(
        277.9130614583274
    )


def test_fractional_pitch_volume_is_linear():
    a = resolve_internal_profile(InternalThreadParameters(6.0, 1.0, 5.0))
    b = resolve_internal_profile(InternalThreadParameters(6.0, 1.0, 5.5))
    assert b.expected_cavity_volume_mm3 == pytest.approx(
        a.expected_cavity_volume_mm3 * 1.1
    )


@pytest.mark.parametrize(
    "args",
    [
        (float("nan"), 1.0, 5.0),
        (6.0, float("inf"), 5.0),
        (0.0, 1.0, 5.0),
        (6.0, 0.0, 5.0),
        (6.0, 1.0, 0.0),
        (6.0, 1.0, 0.5),
        (6.0, 20.0, 20.0),
    ],
)
def test_invalid_thread_parameters_rejected(args):
    with pytest.raises(InternalHelicalParameterError):
        InternalThreadParameters(*args)


@pytest.mark.parametrize(
    "outer",
    [float("nan"), float("inf"), 6.0, 5.0, 0.0, -1.0],
)
def test_invalid_outer_envelope_rejected(outer):
    with pytest.raises(InternalHelicalParameterError):
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, outer)


def test_outer_envelope_must_exceed_major_diameter():
    with pytest.raises(InternalHelicalParameterError):
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 6.0)
    params = CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0, 10.0)
    assert params.thread.axial_reference_mm == 10.0
    assert params.profile.expected_material_volume_mm3(10.0) == pytest.approx(
        277.9130614583274
    )


def test_parameter_error_is_geometry_error():
    with pytest.raises(GeometryError):
        InternalThreadParameters(0.0, 1.0, 5.0)


def test_canonical_phase_correction_relationships():
    assert canonical_phase_correction_deg(1.0, 1.0) == pytest.approx(135.0)
    assert canonical_phase_correction_deg(0.5, 1.0) == pytest.approx(315.0)
    assert root_center_phase_before_normalization_deg(1.0, 1.0) == pytest.approx(225.0)
    # Correction plus pre-normalization phase is a full turn (canonical zero).
    for e in (0.5, 1.0):
        total = canonical_phase_correction_deg(e, 1.0) + (
            root_center_phase_before_normalization_deg(e, 1.0)
        )
        assert total % 360.0 == pytest.approx(0.0, abs=1e-9)


def test_internal_construction_settings_validation():
    params = InternalConstructionParameters()
    assert params.overlength_mm == 1.0
    assert params.root_overlap_mm == 0.002
    with pytest.raises(InternalHelicalParameterError):
        InternalConstructionParameters(root_overlap_mm=0.02)
    with pytest.raises(InternalHelicalParameterError):
        InternalConstructionParameters(surface_degree=2)
    with pytest.raises(InternalHelicalParameterError):
        InternalConstructionParameters(station_density=0)
    with pytest.raises(InternalHelicalParameterError):
        InternalConstructionParameters(overlength_mm=float("nan"))
