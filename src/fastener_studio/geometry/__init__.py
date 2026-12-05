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
    VisualThreadComplexityExceeded,
    VisualThreadRegionTooShort,
    UnsupportedThreadRepresentation,
)
from .external_body import build_external_body
from .countersunk_head import CountersunkHeadGeometry, build_countersunk_fastener
from .hex_nut import HexNutGeometry, build_hex_nut
from .set_screw import SetScrewGeometry, build_set_screw
from .hex_head import (
    COORDINATE_SYSTEM,
    GEOMETRY_CHECK_TOLERANCE_MM,
    HEX_VERTEX_START_DEG,
    HexHeadGeometry,
    build_hex_head_fastener,
)
from .options import GeometryOptions, ThreadRepresentation
from .socket_head import SocketHeadGeometry, build_socket_head_fastener
from .button_head import ButtonHeadGeometry, build_button_head_fastener
from .washer import WasherGeometry, build_plain_washer
from .visual_thread import (
    MAX_VISUAL_GROOVES,
    VisualGroovePlan,
    VisualThreadParameters,
    plan_visual_grooves,
    visual_thread_parameters,
)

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
    "CountersunkHeadGeometry",
    "HexNutGeometry",
    "SetScrewGeometry",
    "InconsistentGeometryDimension",
    "InvalidGeometry",
    "MissingGeometryDimension",
    "SocketHeadGeometry",
    "WasherGeometry",
    "StepValidationFailure",
    "ThreadRepresentation",
    "UnsupportedComponentGeometry",
    "UnsupportedThreadRepresentation",
    "MAX_VISUAL_GROOVES",
    "VisualGroovePlan",
    "VisualThreadComplexityExceeded",
    "VisualThreadParameters",
    "VisualThreadRegionTooShort",
    "build_diagnostic_box",
    "build_external_body",
    "build_hex_head_fastener",
    "build_countersunk_fastener",
    "build_hex_nut",
    "build_set_screw",
    "build_plain_washer",
    "build_socket_head_fastener",
    "ButtonHeadGeometry",
    "build_button_head_fastener",
    "evaluate_diagnostic",
    "expected_measurements",
    "plan_visual_grooves",
    "visual_thread_parameters",
]
