"""CAD-free helical-thread input, profile and construction contracts."""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ...domain.metric_thread import metric_thread_dimensions
from ..errors import GeometryError


class HelicalParameterError(GeometryError):
    """Invalid or unsupported external helical-thread input."""

    code = "invalid_helical_parameters"


class ConstructionStrategy(StrEnum):
    """Explicitly selectable internal construction strategies."""

    REFINED_D = "refined_d"
    E5 = "e5"


# The accepted research matrix. This is not a claim of arbitrary support.
VALIDATED_REGION: dict[str, Any] = {
    "description": "Synthetic reference specimens verified in M2.1.1-M2.1.3",
    "diameter_pitch_length_mm": [
        (3.0, 0.5, 6.0),
        (4.0, 0.7, 10.0),
        (6.0, 1.0, 20.0),
        (8.0, 1.25, 25.0),
        (10.0, 1.5, 30.0),
        (10.0, 1.0, 30.0),
        (16.0, 2.0, 50.0),
    ],
    "fractional_m6_mm": [5.0, 5.25, 5.5, 5.75, 10.0, 20.0],
    "note": (
        "The mathematical input contract is broader than the experimentally "
        "validated reference set. Small-pitch diagnostics are not automatically "
        "supported for arbitrary catalogue dimensions."
    ),
}


@dataclass(frozen=True, slots=True)
class HelicalThreadParameters:
    """Validated external helical-thread request (millimetres).

    The thread is single-start right-hand, lead = pitch. The default axial
    reference is Z=0 and the body occupies [reference-length, reference].
    Phase is canonical: profile root at the construction origin, advancing
    toward negative Z; all strategies use this same convention.
    """

    nominal_diameter_mm: float
    pitch_mm: float
    length_mm: float
    axial_reference_mm: float = 0.0
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D

    def __post_init__(self) -> None:
        for name, value in (
            ("nominal_diameter_mm", self.nominal_diameter_mm),
            ("pitch_mm", self.pitch_mm),
            ("length_mm", self.length_mm),
            ("axial_reference_mm", self.axial_reference_mm),
        ):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise HelicalParameterError(
                    f"{name} must be a finite number.", field=name
                )
            if not math.isfinite(float(value)):
                raise HelicalParameterError(
                    f"{name} must be finite.", field=name
                )
        if self.nominal_diameter_mm <= 0:
            raise HelicalParameterError(
                "nominal_diameter_mm must be positive.",
                field="nominal_diameter_mm",
            )
        if self.pitch_mm <= 0:
            raise HelicalParameterError("pitch_mm must be positive.", field="pitch_mm")
        if self.length_mm < self.pitch_mm:
            raise HelicalParameterError(
                "length_mm must be at least one pitch for this implementation.",
                field="length_mm",
                details={"length_mm": self.length_mm, "pitch_mm": self.pitch_mm},
            )
        try:
            dims = metric_thread_dimensions(
                float(self.nominal_diameter_mm), float(self.pitch_mm)
            )
        except ValueError as exc:
            raise HelicalParameterError(
                f"The diameter/pitch pair is not geometrically feasible: {exc}",
                field="pitch_mm",
                details={
                    "nominal_diameter_mm": self.nominal_diameter_mm,
                    "pitch_mm": self.pitch_mm,
                },
            ) from exc
        if dims.external_design_minor_diameter_mm <= 0:
            raise HelicalParameterError(
                "The external-design minor diameter is not positive.",
                field="pitch_mm",
            )
        strategy = self.strategy
        if isinstance(strategy, str) and not isinstance(strategy, ConstructionStrategy):
            try:
                strategy = ConstructionStrategy(strategy)
            except ValueError as exc:
                raise HelicalParameterError(
                    f"Unknown construction strategy {strategy!r}.",
                    field="strategy",
                    details={"implemented": [item.value for item in ConstructionStrategy]},
                ) from exc
            object.__setattr__(self, "strategy", strategy)
        if not isinstance(strategy, ConstructionStrategy):
            raise HelicalParameterError(
                "strategy must be a ConstructionStrategy value.", field="strategy"
            )


@dataclass(frozen=True, slots=True)
class ConstructionParameters:
    """Numerical construction settings, separate from the mathematical profile."""

    station_density: int = 12
    surface_degree: int = 3
    root_overlap_mm: float = 0.002
    root_core_offset_mm: float = 0.002
    overlength_mm: float = 1.0
    sewing_tolerance: float = 1e-5
    block_pitches: int = 5
    algorithm_revision: str = "M2.2.2-D1/E5-2"

    def __post_init__(self) -> None:
        if not isinstance(self.station_density, int) or self.station_density < 1:
            raise HelicalParameterError(
                "station_density must be a positive integer.",
                field="station_density",
            )
        if self.surface_degree != 3:
            raise HelicalParameterError(
                "The validated construction uses surface_degree=3 only.",
                field="surface_degree",
            )
        for name, value in (
            ("root_overlap_mm", self.root_overlap_mm),
            ("root_core_offset_mm", self.root_core_offset_mm),
            ("overlength_mm", self.overlength_mm),
            ("sewing_tolerance", self.sewing_tolerance),
        ):
            if not math.isfinite(float(value)) or value < 0:
                raise HelicalParameterError(f"{name} must be finite and non-negative.", field=name)
        if self.root_overlap_mm > 0.01:
            raise HelicalParameterError(
                "root_overlap_mm above 0.01 is outside the validated construction range.",
                field="root_overlap_mm",
            )
        if not isinstance(self.block_pitches, int) or self.block_pitches < 1:
            raise HelicalParameterError(
                "block_pitches must be a positive integer.", field="block_pitches"
            )


@dataclass(frozen=True, slots=True)
class HelicalProfile:
    """Resolved synthetic external-design axial profile."""

    nominal_diameter_mm: float
    pitch_mm: float
    length_mm: float
    fundamental_height_mm: float
    pitch_diameter_mm: float
    internal_minor_diameter_mm: float
    root_diameter_mm: float
    major_radius_mm: float
    root_radius_mm: float
    crest_width_mm: float
    root_width_mm: float
    flank_width_mm: float
    radial_depth_mm: float
    included_flank_angle_deg: float = 60.0
    right_hand: bool = True
    starts: int = 1

    @property
    def pitch_radius_mm(self) -> float:
        return self.pitch_diameter_mm / 2.0

    @property
    def expected_volume_mm3(self) -> float:
        r = self.major_radius_mm
        rr = self.root_radius_mm
        mean_r2 = (
            self.crest_width_mm * r * r
            + self.root_width_mm * rr * rr
            + 2.0
            * (self.flank_width_mm / 3.0)
            * (r * r + r * rr + rr * rr)
        ) / self.pitch_mm
        return math.pi * self.length_mm * mean_r2


def resolve_profile(parameters: HelicalThreadParameters) -> HelicalProfile:
    """Resolve the accepted synthetic external profile without mutating inputs."""
    dims = metric_thread_dimensions(
        float(parameters.nominal_diameter_mm), float(parameters.pitch_mm)
    )
    p = float(parameters.pitch_mm)
    d = float(parameters.nominal_diameter_mm)
    return HelicalProfile(
        nominal_diameter_mm=d,
        pitch_mm=p,
        length_mm=float(parameters.length_mm),
        fundamental_height_mm=dims.fundamental_height_mm,
        pitch_diameter_mm=dims.basic_pitch_diameter_mm,
        internal_minor_diameter_mm=dims.internal_minor_diameter_mm,
        root_diameter_mm=dims.external_design_minor_diameter_mm,
        major_radius_mm=d / 2.0,
        root_radius_mm=dims.external_design_minor_diameter_mm / 2.0,
        crest_width_mm=p / 8.0,
        root_width_mm=p / 6.0,
        flank_width_mm=17.0 * p / 48.0,
        radial_depth_mm=17.0 * dims.fundamental_height_mm / 24.0,
    )


__all__ = [
    "VALIDATED_REGION",
    "ConstructionParameters",
    "ConstructionStrategy",
    "HelicalParameterError",
    "HelicalProfile",
    "HelicalThreadParameters",
    "resolve_profile",
]
