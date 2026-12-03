"""Shared basic metric-thread mathematics.

This module is independent of CadQuery, OCP, catalogues and component families.
All values are explicit millimetre inputs and are not rounded to a nominal table.
The relationships are mathematical, not a production or tolerance-class dataset.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MetricThreadDimensions:
    nominal_major_diameter_mm: float
    pitch_mm: float
    fundamental_height_mm: float
    basic_pitch_diameter_mm: float
    internal_minor_diameter_mm: float
    external_basic_minor_diameter_mm: float
    external_design_minor_diameter_mm: float

    def as_dict(self) -> dict[str, float]:
        return {
            "nominal_major_diameter_mm": self.nominal_major_diameter_mm,
            "pitch_mm": self.pitch_mm,
            "fundamental_height_mm": self.fundamental_height_mm,
            "basic_pitch_diameter_mm": self.basic_pitch_diameter_mm,
            "internal_minor_diameter_mm": self.internal_minor_diameter_mm,
            "external_basic_minor_diameter_mm": self.external_basic_minor_diameter_mm,
            "external_design_minor_diameter_mm": self.external_design_minor_diameter_mm,
        }


@dataclass(frozen=True, slots=True)
class BasicThreadProfile:
    """Axial/radial widths for a non-helical basic 60-degree profile."""

    nominal_major_diameter_mm: float
    pitch_mm: float
    crest_width_mm: float
    root_width_mm: float
    flank_axial_mm: float
    radial_depth_mm: float
    crest_diameter_mm: float
    root_diameter_mm: float
    included_flank_angle_deg: float = 60.0

    @property
    def axial_width_sum_mm(self) -> float:
        return self.crest_width_mm + 2.0 * self.flank_axial_mm + self.root_width_mm


@dataclass(frozen=True, slots=True)
class RoundedRootGeometry:
    """Mathematically defined 60-degree external rounded-root candidate."""

    radius_mm: float
    centre_radius_mm: float
    tangent_radius_mm: float
    tangent_half_axial_mm: float
    root_axial_width_mm: float
    tangent_slope: float


def metric_thread_dimensions(
    nominal_major_diameter_mm: float, pitch_mm: float
) -> MetricThreadDimensions:
    """Return basic ISO-style metric thread dimensions for explicit inputs."""

    if not math.isfinite(nominal_major_diameter_mm) or not math.isfinite(pitch_mm):
        raise ValueError("Nominal diameter and pitch must be finite.")
    if nominal_major_diameter_mm <= 0 or pitch_mm <= 0:
        raise ValueError("Nominal diameter and pitch must be positive.")
    h = math.sqrt(3.0) * pitch_mm / 2.0
    d2 = nominal_major_diameter_mm - 3.0 * h / 4.0
    d1 = nominal_major_diameter_mm - 5.0 * h / 4.0
    d3 = nominal_major_diameter_mm - 17.0 * h / 12.0
    if d3 <= 0 or d1 <= 0 or d2 <= 0:
        raise ValueError("The nominal diameter and pitch produce a non-positive derived diameter.")
    if not (nominal_major_diameter_mm > d2 > d1 > d3 > 0):
        raise ValueError("Derived diameters are not ordered major > pitch > basic minor > design minor.")
    return MetricThreadDimensions(
        nominal_major_diameter_mm=nominal_major_diameter_mm,
        pitch_mm=pitch_mm,
        fundamental_height_mm=h,
        basic_pitch_diameter_mm=d2,
        internal_minor_diameter_mm=d1,
        external_basic_minor_diameter_mm=d1,
        external_design_minor_diameter_mm=d3,
    )


def external_basic_profile(nominal_major_diameter_mm: float, pitch_mm: float) -> BasicThreadProfile:
    dims = metric_thread_dimensions(nominal_major_diameter_mm, pitch_mm)
    depth = 5.0 * dims.fundamental_height_mm / 8.0
    profile = BasicThreadProfile(
        nominal_major_diameter_mm=nominal_major_diameter_mm,
        pitch_mm=pitch_mm,
        crest_width_mm=pitch_mm / 8.0,
        root_width_mm=pitch_mm / 4.0,
        flank_axial_mm=5.0 * pitch_mm / 16.0,
        radial_depth_mm=depth,
        crest_diameter_mm=nominal_major_diameter_mm,
        root_diameter_mm=dims.external_basic_minor_diameter_mm,
    )
    _check_profile_widths(profile)
    return profile


def internal_basic_profile(nominal_major_diameter_mm: float, pitch_mm: float) -> BasicThreadProfile:
    dims = metric_thread_dimensions(nominal_major_diameter_mm, pitch_mm)
    depth = 5.0 * dims.fundamental_height_mm / 8.0
    profile = BasicThreadProfile(
        nominal_major_diameter_mm=nominal_major_diameter_mm,
        pitch_mm=pitch_mm,
        crest_width_mm=pitch_mm / 4.0,
        root_width_mm=pitch_mm / 8.0,
        flank_axial_mm=5.0 * pitch_mm / 16.0,
        radial_depth_mm=depth,
        crest_diameter_mm=dims.internal_minor_diameter_mm,
        root_diameter_mm=nominal_major_diameter_mm,
    )
    _check_profile_widths(profile)
    return profile


def _check_profile_widths(profile: BasicThreadProfile) -> None:
    if not math.isclose(profile.axial_width_sum_mm, profile.pitch_mm, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("Basic thread profile axial widths do not sum to exactly one pitch.")
    if profile.radial_depth_mm <= 0 or profile.crest_diameter_mm <= 0 or profile.root_diameter_mm <= 0:
        raise ValueError("Basic thread profile has a non-positive dimension.")


def rounded_root_geometry(
    nominal_major_diameter_mm: float, pitch_mm: float, radius_mm: float | None = None
) -> RoundedRootGeometry:
    """Candidate rounded-root geometry for research comparison only.

    The root radius defaults to H/6. The circle is tangent to the two 60-degree
    flanks and its lowest point is the external design-profile diameter d3. This
    function is not used by the selected default profile.
    """

    dims = metric_thread_dimensions(nominal_major_diameter_mm, pitch_mm)
    radius = dims.fundamental_height_mm / 6.0 if radius_mm is None else radius_mm
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Rounded-root radius must be finite and positive.")
    slope = math.sqrt(3.0)
    half_axial = radius * math.sin(math.radians(60.0))
    tangent_radius = dims.external_design_minor_diameter_mm / 2.0 + radius * (1.0 - math.cos(math.radians(60.0)))
    centre_radius = dims.external_design_minor_diameter_mm / 2.0 + radius
    return RoundedRootGeometry(
        radius_mm=radius,
        centre_radius_mm=centre_radius,
        tangent_radius_mm=tangent_radius,
        tangent_half_axial_mm=half_axial,
        root_axial_width_mm=2.0 * half_axial,
        tangent_slope=slope,
    )


__all__ = [
    "BasicThreadProfile",
    "MetricThreadDimensions",
    "RoundedRootGeometry",
    "external_basic_profile",
    "internal_basic_profile",
    "metric_thread_dimensions",
    "rounded_root_geometry",
]
