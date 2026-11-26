"""Geometry generation. Only the M1.1 diagnostic solid lives here.

Production fastener generators (heads, drives, threads, nuts, washers) are
deliberately absent and must not be added to this module by accident: the
diagnostic solid is a foundation self-check, not a product component.
"""

from .diagnostic import (
    BOUNDING_TOLERANCE_MM,
    VOLUME_RELATIVE_TOLERANCE,
    build_diagnostic_box,
    evaluate_diagnostic,
    expected_measurements,
)

__all__ = [
    "BOUNDING_TOLERANCE_MM",
    "VOLUME_RELATIVE_TOLERANCE",
    "build_diagnostic_box",
    "evaluate_diagnostic",
    "expected_measurements",
]
