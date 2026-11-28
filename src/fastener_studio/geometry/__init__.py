"""Geometry generation.

M1.1 diagnostic solid plus the M1.4.1 independent simplified generator for
external-hexagonal headed fasteners. Fastener-family generators beyond the
hexagonal head are deliberately absent.
"""

from .diagnostic import (
    BOUNDING_TOLERANCE_MM,
    VOLUME_RELATIVE_TOLERANCE,
    build_diagnostic_box,
    evaluate_diagnostic,
    expected_measurements,
)
from .errors import (
    CadKernelFailure,
    GeometryError,
    InconsistentGeometryDimension,
    InvalidGeometry,
    MissingGeometryDimension,
    StepValidationFailure,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from .hex_head import (
    COORDINATE_SYSTEM,
    GEOMETRY_CHECK_TOLERANCE_MM,
    HEX_VERTEX_START_DEG,
    HexHeadGeometry,
    build_hex_head_fastener,
)
from .options import GeometryOptions, ThreadRepresentation

__all__ = [
    "BOUNDING_TOLERANCE_MM",
    "COORDINATE_SYSTEM",
    "GEOMETRY_CHECK_TOLERANCE_MM",
    "HEX_VERTEX_START_DEG",
    "VOLUME_RELATIVE_TOLERANCE",
    "CadKernelFailure",
    "GeometryError",
    "GeometryOptions",
    "HexHeadGeometry",
    "InconsistentGeometryDimension",
    "InvalidGeometry",
    "MissingGeometryDimension",
    "StepValidationFailure",
    "ThreadRepresentation",
    "UnsupportedComponentGeometry",
    "UnsupportedThreadRepresentation",
    "build_diagnostic_box",
    "build_hex_head_fastener",
    "evaluate_diagnostic",
    "expected_measurements",
]
