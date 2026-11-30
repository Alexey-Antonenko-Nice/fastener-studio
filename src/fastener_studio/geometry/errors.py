"""Structured geometry-generation failures.

Geometry errors reuse the domain error envelope (``code``, ``message``,
``field``, ``dataset_id``, ``details``) so a future API layer can serialise them
without exposing kernel tracebacks. They are raised before or after kernel work,
never by rewriting the requested dimensions: a solid that cannot be built from
the resolved values is reported, not silently repaired.
"""

from __future__ import annotations

from ..domain.errors import DomainError


class GeometryError(DomainError):
    """Base class for generation, validation and STEP failures."""

    code = "geometry_error"


class UnsupportedComponentGeometry(GeometryError):
    """The resolved classification is outside this generator's feature set."""

    code = "unsupported_geometry"


class UnsupportedThreadRepresentation(GeometryError):
    """A thread representation was requested that is not implemented."""

    code = "unsupported_thread_representation"


class MissingGeometryDimension(GeometryError):
    """A dimension required by the requested feature is absent."""

    code = "missing_geometry_dimension"


class InconsistentGeometryDimension(GeometryError):
    """Resolved dimensions cannot describe the requested geometry."""

    code = "inconsistent_geometry_dimension"


class VisualThreadComplexityExceeded(GeometryError):
    """The planned visual groove count exceeds the measured safe budget."""

    code = "visual_thread_complexity_exceeded"


class VisualThreadRegionTooShort(GeometryError):
    """The requested visual representation cannot place a complete groove."""

    code = "visual_thread_region_too_short"


class CadKernelFailure(GeometryError):
    """The CAD kernel refused or failed a construction step."""

    code = "cad_kernel_failure"


class InvalidGeometry(GeometryError):
    """The kernel produced a shape that fails the geometry contract."""

    code = "invalid_geometry"


class StepValidationFailure(GeometryError):
    """A STEP round-trip changed the solid beyond the accepted tolerance."""

    code = "step_validation_failure"


__all__ = [
    "CadKernelFailure",
    "GeometryError",
    "InconsistentGeometryDimension",
    "InvalidGeometry",
    "MissingGeometryDimension",
    "StepValidationFailure",
    "UnsupportedComponentGeometry",
    "VisualThreadComplexityExceeded",
    "VisualThreadRegionTooShort",
    "UnsupportedThreadRepresentation",
]
