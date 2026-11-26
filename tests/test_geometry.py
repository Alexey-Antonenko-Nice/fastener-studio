"""Diagnostic solid geometry (requires CadQuery)."""

from __future__ import annotations

import pytest

from fastener_studio.geometry.diagnostic import (
    BOUNDING_TOLERANCE_MM,
    build_diagnostic_box,
    evaluate_diagnostic,
    expected_measurements,
)

pytestmark = pytest.mark.cad


def test_diagnostic_box_is_one_valid_solid() -> None:
    evaluation = evaluate_diagnostic(build_diagnostic_box())
    assert evaluation["measured"]["solid_count"] == 1
    assert evaluation["measured"]["valid"] is True
    assert evaluation["problems"] == []
    assert evaluation["checks"] == {
        "single_valid_solid": True,
        "bounding_box": True,
        "volume": True,
    }


def test_dimensions_match_the_documented_block() -> None:
    evaluation = evaluate_diagnostic(build_diagnostic_box())
    assert evaluation["expected"] == {
        "size_mm": [40.0, 20.0, 10.0],
        "volume_mm3": 8000.0,
        "solid_count": 1,
    }
    assert evaluation["measured"]["size_mm"] == pytest.approx(
        [40.0, 20.0, 10.0], abs=BOUNDING_TOLERANCE_MM
    )
    assert evaluation["measured"]["volume_mm3"] == pytest.approx(8000.0, rel=1e-9)
    assert evaluation["tolerances"] == {
        "bounding_mm": BOUNDING_TOLERANCE_MM,
        "volume_relative": 1e-6,
    }


def test_block_is_centred_on_the_origin() -> None:
    box = build_diagnostic_box().BoundingBox()
    assert (box.xmin, box.xmax) == pytest.approx((-20.0, 20.0), abs=1e-9)
    assert (box.ymin, box.ymax) == pytest.approx((-10.0, 10.0), abs=1e-9)
    assert (box.zmin, box.zmax) == pytest.approx((-5.0, 5.0), abs=1e-9)


def test_expected_measurements_reject_invalid_sizes() -> None:
    with pytest.raises(ValueError):
        expected_measurements((0.0, 10.0, 10.0))
    with pytest.raises(ValueError):
        build_diagnostic_box((40.0, 20.0))
