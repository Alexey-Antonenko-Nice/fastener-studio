"""CAD-free contracts for the reusable isolated internal helical thread.

This module deliberately does not import CadQuery. The internal profile is an
independent idealized cavity envelope, not the accepted external design
profile, and no ISO/DIN tolerance or manufacturing allowance is encoded.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..errors import GeometryError


class InternalHelicalParameterError(GeometryError):
    """Invalid isolated internal helical-thread input."""

    code = "invalid_internal_helical_parameters"


class InternalHelicalConstructionError(GeometryError):
    """A mathematically valid internal request that could not be constructed."""

    code = "internal_helical_construction_failed"


@dataclass(frozen=True, slots=True)
class InternalThreadParameters:
    """Validated internal-thread request in millimetres.

    The cavity occupies ``[axial_reference_mm, axial_reference_mm + length_mm]``.
    It is a single-start right-hand helix with lead equal to pitch.
    """

    nominal_diameter_mm: float
    pitch_mm: float
    length_mm: float
    axial_reference_mm: float = 0.0

    def __post_init__(self) -> None:
        for name, value in (
            ("nominal_diameter_mm", self.nominal_diameter_mm),
            ("pitch_mm", self.pitch_mm),
            ("length_mm", self.length_mm),
            ("axial_reference_mm", self.axial_reference_mm),
        ):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise InternalHelicalParameterError(
                    f"{name} must be a finite number.", field=name
                )
            if not math.isfinite(float(value)):
                raise InternalHelicalParameterError(
                    f"{name} must be finite.", field=name
                )
        if self.nominal_diameter_mm <= 0:
            raise InternalHelicalParameterError(
                "nominal_diameter_mm must be positive.",
                field="nominal_diameter_mm",
            )
        if self.pitch_mm <= 0:
            raise InternalHelicalParameterError(
                "pitch_mm must be positive.", field="pitch_mm"
            )
        if self.length_mm < self.pitch_mm:
            raise InternalHelicalParameterError(
                "length_mm must be at least one pitch.",
                field="length_mm",
                details={"length_mm": self.length_mm, "pitch_mm": self.pitch_mm},
            )
        h = math.sqrt(3.0) * self.pitch_mm / 2.0
        d1 = self.nominal_diameter_mm - 5.0 * h / 4.0
        if not math.isfinite(d1) or d1 <= 0.0:
            raise InternalHelicalParameterError(
                "The derived internal minor diameter must be positive and finite.",
                field="pitch_mm",
                details={
                    "nominal_diameter_mm": self.nominal_diameter_mm,
                    "pitch_mm": self.pitch_mm,
                    "internal_minor_diameter_mm": d1,
                },
            )


@dataclass(frozen=True, slots=True)
class CylindricalInternalSpecimenParameters:
    """Request for an internally threaded plain cylindrical research specimen."""

    nominal_diameter_mm: float
    pitch_mm: float
    length_mm: float
    outer_diameter_mm: float
    axial_reference_mm: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.outer_diameter_mm, (int, float)) or isinstance(
            self.outer_diameter_mm, bool
        ):
            raise InternalHelicalParameterError(
                "outer_diameter_mm must be a finite number.", field="outer_diameter_mm"
            )
        if not math.isfinite(float(self.outer_diameter_mm)):
            raise InternalHelicalParameterError(
                "outer_diameter_mm must be finite.", field="outer_diameter_mm"
            )
        if self.outer_diameter_mm <= self.nominal_diameter_mm:
            raise InternalHelicalParameterError(
                "outer_diameter_mm must exceed the internal major diameter.",
                field="outer_diameter_mm",
                details={
                    "outer_diameter_mm": self.outer_diameter_mm,
                    "nominal_diameter_mm": self.nominal_diameter_mm,
                },
            )
        # Reuse the strict thread input validation.
        InternalThreadParameters(
            self.nominal_diameter_mm,
            self.pitch_mm,
            self.length_mm,
            self.axial_reference_mm,
        )

    @property
    def thread(self) -> InternalThreadParameters:
        return InternalThreadParameters(
            self.nominal_diameter_mm,
            self.pitch_mm,
            self.length_mm,
            self.axial_reference_mm,
        )

    @property
    def profile(self) -> InternalHelicalProfile:
        return resolve_internal_profile(self.thread)


@dataclass(frozen=True, slots=True)
class InternalHelicalProfile:
    """Idealized internal material/cavity profile.

    ``crest_width_mm`` is the internal material crest width at the minor
    diameter (P/4). ``root_width_mm`` is the internal material root width at
    the major diameter (P/8). For the cavity tool the radial roles reverse:
    its major-radius plateau has width root_width and its minor-radius plateau
    has width crest_width.
    """

    nominal_diameter_mm: float
    pitch_mm: float
    length_mm: float
    fundamental_height_mm: float
    pitch_diameter_mm: float
    internal_minor_diameter_mm: float
    major_radius_mm: float
    minor_radius_mm: float
    radial_depth_mm: float
    crest_width_mm: float
    root_width_mm: float
    flank_width_mm: float
    included_flank_angle_deg: float = 60.0
    right_hand: bool = True
    starts: int = 1

    @property
    def pitch_radius_mm(self) -> float:
        return self.pitch_diameter_mm / 2.0

    @property
    def width_sum_mm(self) -> float:
        return self.crest_width_mm + self.root_width_mm + 2.0 * self.flank_width_mm

    @property
    def theoretical_pitch_line_thickness_mm(self) -> float:
        return self.pitch_mm / 2.0

    @property
    def mean_squared_cavity_radius_mm2(self) -> float:
        r = self.major_radius_mm
        rr = self.minor_radius_mm
        return (
            self.root_width_mm * r * r
            + self.crest_width_mm * rr * rr
            + 2.0
            * (self.flank_width_mm / 3.0)
            * (r * r + r * rr + rr * rr)
        ) / self.pitch_mm

    @property
    def expected_cavity_volume_mm3(self) -> float:
        return math.pi * self.length_mm * self.mean_squared_cavity_radius_mm2

    def expected_material_volume_mm3(self, outer_diameter_mm: float) -> float:
        ro = outer_diameter_mm / 2.0
        if ro <= self.major_radius_mm:
            raise InternalHelicalParameterError(
                "outer_diameter_mm must exceed the internal major diameter.",
                field="outer_diameter_mm",
            )
        return math.pi * ro * ro * self.length_mm - self.expected_cavity_volume_mm3


def resolve_internal_profile(
    parameters: InternalThreadParameters,
) -> InternalHelicalProfile:
    """Resolve the independent internal profile from nominal D/P/length."""
    d = float(parameters.nominal_diameter_mm)
    p = float(parameters.pitch_mm)
    h = math.sqrt(3.0) * p / 2.0
    d2 = d - 3.0 * h / 4.0
    d1 = d - 5.0 * h / 4.0
    return InternalHelicalProfile(
        nominal_diameter_mm=d,
        pitch_mm=p,
        length_mm=float(parameters.length_mm),
        fundamental_height_mm=h,
        pitch_diameter_mm=d2,
        internal_minor_diameter_mm=d1,
        major_radius_mm=d / 2.0,
        minor_radius_mm=d1 / 2.0,
        radial_depth_mm=(d - d1) / 2.0,
        crest_width_mm=p / 4.0,
        root_width_mm=p / 8.0,
        flank_width_mm=5.0 * p / 16.0,
    )


def root_center_phase_before_normalization_deg(
    overlength_mm: float, pitch_mm: float
) -> float:
    """Historical construction root-centre angle at the lower trim plane.

    This describes the recovered Candidate A construction only; it is not the
    canonical output phase. Positive angle is measured +X toward +Y.
    """
    return math.degrees(
        (2.0 * math.pi * float(overlength_mm) / float(pitch_mm) - 3.0 * math.pi / 4.0)
        % (2.0 * math.pi)
    )


def canonical_phase_correction_deg(overlength_mm: float, pitch_mm: float) -> float:
    """Rotation needed to place the root-plateau centre on +X at the reference."""
    return math.degrees(
        (3.0 * math.pi / 4.0 - 2.0 * math.pi * float(overlength_mm) / float(pitch_mm))
        % (2.0 * math.pi)
    )


@dataclass(frozen=True, slots=True)
class InternalConstructionParameters:
    """Numerical settings for the recovered Candidate A internal construction.

    These values are numerical stabilization/approximation settings, not part
    of the mathematical profile.
    """

    station_density: int = 12
    surface_degree: int = 3
    root_overlap_mm: float = 0.002
    root_core_offset_mm: float = 0.0
    overlength_mm: float = 1.0
    sewing_tolerance: float = 1e-5
    algorithm_revision: str = "M2.4.2-I1"

    def __post_init__(self) -> None:
        if not isinstance(self.station_density, int) or self.station_density < 1:
            raise InternalHelicalParameterError(
                "station_density must be a positive integer.", field="station_density"
            )
        if self.surface_degree != 3:
            raise InternalHelicalParameterError(
                "The recovered construction uses surface_degree=3 only.",
                field="surface_degree",
            )
        for name, value in (
            ("root_overlap_mm", self.root_overlap_mm),
            ("root_core_offset_mm", self.root_core_offset_mm),
            ("overlength_mm", self.overlength_mm),
            ("sewing_tolerance", self.sewing_tolerance),
        ):
            if not math.isfinite(float(value)) or value < 0:
                raise InternalHelicalParameterError(
                    f"{name} must be finite and non-negative.", field=name
                )
        if self.root_overlap_mm > 0.01:
            raise InternalHelicalParameterError(
                "root_overlap_mm above 0.01 is outside the recovered construction range.",
                field="root_overlap_mm",
            )


__all__ = [
    "CylindricalInternalSpecimenParameters",
    "InternalConstructionParameters",
    "InternalHelicalConstructionError",
    "InternalHelicalParameterError",
    "InternalHelicalProfile",
    "InternalThreadParameters",
    "canonical_phase_correction_deg",
    "resolve_internal_profile",
    "root_center_phase_before_normalization_deg",
]
