"""Deterministic diagnostic solid for foundation self-checks.

The solid is a plain rectangular block, not a fastener, and must not be exposed
as a supported product component. It exists only to prove that the CAD path
works: kernel import, measurement, STEP export and STEP re-import.
"""

from __future__ import annotations

import math
from typing import Any

import cadquery as cq

from ..cad.protocol import DIAGNOSTIC_BOX_MM
from .measure import measure_shape

BOUNDING_TOLERANCE_MM = 1e-6
VOLUME_RELATIVE_TOLERANCE = 1e-6

Size = tuple[float, float, float]


def _validate_size(size_mm: Size) -> Size:
    if len(size_mm) != 3:
        raise ValueError("diagnostic size must have exactly three dimensions")
    values = tuple(float(value) for value in size_mm)
    if any(not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("diagnostic size dimensions must be finite and positive")
    return values  # type: ignore[return-value]


def build_diagnostic_box(size_mm: Size = DIAGNOSTIC_BOX_MM) -> Any:
    """Build the diagnostic block centred on the origin (millimetres)."""

    x, y, z = _validate_size(size_mm)
    return cq.Workplane("XY").box(x, y, z, centered=(True, True, True)).val()


def expected_measurements(size_mm: Size = DIAGNOSTIC_BOX_MM) -> dict[str, Any]:
    x, y, z = _validate_size(size_mm)
    return {
        "size_mm": [x, y, z],
        "volume_mm3": x * y * z,
        "solid_count": 1,
    }


def evaluate_diagnostic(solid: Any, size_mm: Size = DIAGNOSTIC_BOX_MM) -> dict[str, Any]:
    """Measure the solid and check it against the documented expectations."""

    measured = measure_shape(solid)
    expected = expected_measurements(size_mm)
    problems: list[str] = []

    single_valid = measured["solid_count"] == 1 and measured["valid"]
    if not single_valid:
        problems.append(
            "expected exactly one valid solid, measured "
            f"{measured['solid_count']} solid(s) with valid={measured['valid']}"
        )

    bounding_ok = all(
        abs(actual - target) <= BOUNDING_TOLERANCE_MM
        for actual, target in zip(measured["size_mm"], expected["size_mm"])
    )
    if not bounding_ok:
        problems.append(
            "bounding-box size "
            f"{measured['size_mm']} does not match expected {expected['size_mm']}"
        )

    volume_tolerance = VOLUME_RELATIVE_TOLERANCE * expected["volume_mm3"]
    volume_ok = abs(measured["volume_mm3"] - expected["volume_mm3"]) <= volume_tolerance
    if not volume_ok:
        problems.append(
            f"volume {measured['volume_mm3']} mm3 does not match expected "
            f"{expected['volume_mm3']} mm3"
        )

    return {
        "expected": expected,
        "measured": measured,
        "checks": {
            "single_valid_solid": single_valid,
            "bounding_box": bounding_ok,
            "volume": volume_ok,
        },
        "tolerances": {
            "bounding_mm": BOUNDING_TOLERANCE_MM,
            "volume_relative": VOLUME_RELATIVE_TOLERANCE,
        },
        "problems": problems,
    }
