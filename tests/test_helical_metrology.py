"""Independent metrology and deliberate-deviation tests."""
from __future__ import annotations

import math

import pytest

from fastener_studio.geometry.helical import (
    ConstructionStrategy,
    HelicalThreadParameters,
    build_helical_thread,
    fit_lead_from_phase_samples,
)

pytestmark = pytest.mark.cad


def test_phase_fit_detects_deliberate_lead_deviation():
    nominal = 1.0
    angles = [2.0 * math.pi * index / 8.0 for index in range(8)]
    samples = [(angle, 0.03 + angle * (1.035 / (2.0 * math.pi))) for angle in angles]
    measurement = fit_lead_from_phase_samples(samples, nominal)
    assert measurement.lead_mm_per_revolution == pytest.approx(1.035, abs=2e-4)
    assert measurement.handedness == "right"
    assert measurement.max_phase_residual_mm < 1e-9


def test_phase_fit_detects_lefthand_and_phase_offset():
    nominal = 2.0
    angles = [2.0 * math.pi * index / 8.0 for index in range(8)]
    samples = [(angle, 0.7 - angle * (2.08 / (2.0 * math.pi))) for angle in angles]
    measurement = fit_lead_from_phase_samples(samples, nominal)
    assert measurement.lead_mm_per_revolution == pytest.approx(-2.08, abs=2e-4)
    assert measurement.handedness == "left"
    assert measurement.max_phase_residual_mm < 1e-9


def test_nominal_brep_lead_is_independent_and_repeatable():
    result = build_helical_thread(
        HelicalThreadParameters(
            6.0, 1.0, 20.0, strategy=ConstructionStrategy.REFINED_D
        )
    )
    from fastener_studio.geometry.helical.metrology import measure_brep_lead
    measurements = measure_brep_lead(result.solid, result.diagnostics.profile)
    assert len(measurements) == 3
    for measurement in measurements:
        assert abs(measurement.lead_mm_per_revolution - 1.0) < 0.02
        assert measurement.handedness == "right"


def test_m10_e5_brep_lead_with_offset_sections():
    result = build_helical_thread(
        HelicalThreadParameters(
            10.0, 1.0, 30.0, strategy=ConstructionStrategy.E5
        )
    )
    from fastener_studio.geometry.helical.metrology import measure_brep_lead
    measurements = measure_brep_lead(result.solid, result.diagnostics.profile)
    assert len(measurements) == 3
    for measurement in measurements:
        assert abs(measurement.lead_mm_per_revolution - 1.0) <= 0.001
        assert measurement.handedness == "right"
