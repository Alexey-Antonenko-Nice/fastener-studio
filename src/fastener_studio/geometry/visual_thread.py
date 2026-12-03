"""Visual, non-helical thread profile used by the independent generator.

The profile is a set of concentric annular grooves revolved with the body. It is a
**visual modelling convention**, not a functional or normative thread: it carries
no tolerance, fit or engagement semantics and is never described as fully formed
thread.

The profile is a truncated 60-degree V repeated at the resolved thread pitch:

    crest flat 0.15 P -> descending flank 0.35 P -> root flat 0.15 P
    -> ascending flank 0.35 P

With a 60-degree included flank angle, each flank rises by
``h = 0.35 P / tan(30 deg)``, so the groove depth is ~0.606 P. The crest and root
truncations are deliberately wide enough to avoid knife edges and zero-width
grooves. All parameters are derived from the pitch and the nominal diameter; there
are no independent depth/width knobs that could contradict one another.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..domain.metric_thread import external_basic_profile
from .errors import (
    InconsistentGeometryDimension,
    VisualThreadComplexityExceeded,
    VisualThreadRegionTooShort,
)

#: Included angle between the two flanks of the visual V.
VISUAL_INCLUDED_FLANK_ANGLE_DEG = 60.0
#: The external visual profile now derives from the shared basic metric profile:
#: crest P/8, root P/4, each flank 5P/16, radial depth 5H/8, root d1.
#: Kept as named constants for metadata/backward-compatible imports.
VISUAL_CREST_WIDTH_RATIO = 1.0 / 8.0
VISUAL_ROOT_WIDTH_RATIO = 1.0 / 4.0
VISUAL_FLANK_AXIAL_RATIO = 5.0 / 16.0
VISUAL_DEPTH_RATIO = 5.0 * math.sqrt(3.0) / 16.0

#: A remaining crest shorter than this fraction of a pitch is merged into the
#: previous period by reducing the groove count by one (documented phase policy).
MIN_VISUAL_TAIL_RATIO = 0.02
#: Numerical threshold for treating concatenated computed points as distinct.
POINT_EPSILON_MM = 1e-9
#: Measured practical budget: 132 grooves build in ~0.65 s and 399 grooves in
#: ~2.1 s on the development machine, while 799 grooves take ~5 s. 400 keeps the
#: ordinary visual generator comfortably inside a few seconds and avoids the
#: CadQuery/OCC cost of extremely long synthetic fasteners.
MAX_VISUAL_GROOVES = 400


@dataclass(frozen=True, slots=True)
class VisualThreadParameters:
    """Derived visual groove dimensions for one nominal diameter and pitch."""

    pitch_mm: float
    depth_mm: float
    root_diameter_mm: float
    crest_width_mm: float
    root_width_mm: float
    flank_axial_mm: float
    included_flank_angle_deg: float = VISUAL_INCLUDED_FLANK_ANGLE_DEG


def visual_thread_parameters(
    diameter_mm: float, pitch_mm: float
) -> VisualThreadParameters:
    """Derive the selected external basic flat-root visual profile."""

    if diameter_mm <= 0 or pitch_mm <= 0:
        raise InconsistentGeometryDimension(
            "Visual thread geometry requires positive diameter and pitch.",
            field="thread.pitch",
            details={"diameter_mm": diameter_mm, "pitch_mm": pitch_mm},
        )
    try:
        profile = external_basic_profile(diameter_mm, pitch_mm)
    except ValueError as exc:
        raise InconsistentGeometryDimension(
            "The visual profile requires positive ordered thread diameters.",
            field="thread.pitch",
            details={"diameter_mm": diameter_mm, "pitch_mm": pitch_mm},
        ) from exc
    if profile.root_diameter_mm <= 0:
        raise InconsistentGeometryDimension(
            "The visual groove depth would make the thread root non-positive.",
            field="thread.pitch",
            details={
                "pitch_mm": pitch_mm,
                "diameter_mm": diameter_mm,
                "depth_mm": profile.radial_depth_mm,
                "root_diameter_mm": profile.root_diameter_mm,
            },
        )
    return VisualThreadParameters(
        pitch_mm=pitch_mm,
        depth_mm=profile.radial_depth_mm,
        root_diameter_mm=profile.root_diameter_mm,
        crest_width_mm=profile.crest_width_mm,
        root_width_mm=profile.root_width_mm,
        flank_axial_mm=profile.flank_axial_mm,
    )


@dataclass(frozen=True, slots=True)
class VisualGroovePlan:
    """Deterministic placement of complete visual grooves inside a region."""

    parameters: VisualThreadParameters
    region_start_mm: float
    region_end_mm: float
    groove_count: int
    first_groove_center_mm: float
    last_groove_center_mm: float
    tail_length_mm: float
    tail_adjusted: bool = False


def plan_visual_grooves(
    diameter_mm: float,
    pitch_mm: float,
    region_start_mm: float,
    region_end_mm: float,
) -> VisualGroovePlan:
    """Plan complete grooves between two axial positions.

    The first groove begins with a crest flat at ``region_start_mm``. Only complete
    groove periods are created; any remaining length is a final crest flat. If the
    remaining crest would be shorter than ``MIN_VISUAL_TAIL_RATIO`` of a pitch and
    at least two grooves exist, one period is merged into the tail so a sliver
    crest is not created. This is a documented visual phase policy, not a
    manufacturing runout rule.
    """

    length = region_end_mm - region_start_mm
    if length <= 0:
        raise VisualThreadRegionTooShort(
            "The available visual thread region has no length.",
            field="thread.threaded_length",
            details={
                "region_start_mm": region_start_mm,
                "region_end_mm": region_end_mm,
            },
        )
    parameters = visual_thread_parameters(diameter_mm, pitch_mm)
    count = int(math.floor((length + POINT_EPSILON_MM) / pitch_mm))
    if count < 1:
        raise VisualThreadRegionTooShort(
            "The available visual thread region is shorter than one pitch; a "
            "recognizable complete groove cannot be placed.",
            field="thread.threaded_length",
            details={
                "region_length_mm": length,
                "pitch_mm": pitch_mm,
            },
        )
    tail = length - count * pitch_mm
    tail_adjusted = False
    if tail < POINT_EPSILON_MM:
        tail = 0.0
    elif tail < MIN_VISUAL_TAIL_RATIO * pitch_mm and count > 1:
        count -= 1
        tail += pitch_mm
        tail_adjusted = True
    if count > MAX_VISUAL_GROOVES:
        raise VisualThreadComplexityExceeded(
            "The visual thread would require more grooves than the supported budget.",
            field="thread.threaded_length",
            details={
                "groove_count": count,
                "limit": MAX_VISUAL_GROOVES,
                "pitch_mm": pitch_mm,
                "region_length_mm": length,
            },
        )
    first_center = (
        region_start_mm
        + parameters.crest_width_mm
        + parameters.flank_axial_mm
        + parameters.root_width_mm / 2.0
    )
    return VisualGroovePlan(
        parameters=parameters,
        region_start_mm=region_start_mm,
        region_end_mm=region_end_mm,
        groove_count=count,
        first_groove_center_mm=first_center,
        last_groove_center_mm=first_center + (count - 1) * pitch_mm,
        tail_length_mm=tail,
        tail_adjusted=tail_adjusted,
    )


def append_visual_profile_points(
    points: list[tuple[float, float]],
    plan: VisualGroovePlan,
    crest_radius_mm: float,
) -> list[tuple[float, float]]:
    """Append the groove polyline to ``points`` without duplicate vertices.

    Points are ``(radius_mm, z_mm)`` in the XZ profile. The caller is normally
    already at ``(crest_radius, region_start)``; that duplicate is skipped.
    """

    root_radius = plan.parameters.root_diameter_mm / 2.0
    crest = plan.parameters.crest_width_mm
    flank = plan.parameters.flank_axial_mm
    root = plan.parameters.root_width_mm
    pitch = plan.parameters.pitch_mm

    def append(radius: float, z: float) -> None:
        if not points:
            points.append((radius, z))
            return
        last_radius, last_z = points[-1]
        if (
            abs(radius - last_radius) <= POINT_EPSILON_MM
            and abs(z - last_z) <= POINT_EPSILON_MM
        ):
            return
        points.append((radius, z))

    append(crest_radius_mm, plan.region_start_mm)
    for index in range(plan.groove_count):
        base = plan.region_start_mm + index * pitch
        append(crest_radius_mm, base + crest)
        append(root_radius, base + crest + flank)
        append(root_radius, base + crest + flank + root)
        append(crest_radius_mm, base + pitch)
    if plan.tail_length_mm > POINT_EPSILON_MM:
        append(crest_radius_mm, plan.region_end_mm)
    return points


__all__ = [
    "MIN_VISUAL_TAIL_RATIO",
    "MAX_VISUAL_GROOVES",
    "POINT_EPSILON_MM",
    "VISUAL_CREST_WIDTH_RATIO",
    "VISUAL_DEPTH_RATIO",
    "VISUAL_FLANK_AXIAL_RATIO",
    "VISUAL_INCLUDED_FLANK_ANGLE_DEG",
    "VISUAL_ROOT_WIDTH_RATIO",
    "VisualGroovePlan",
    "VisualThreadParameters",
    "append_visual_profile_points",
    "plan_visual_grooves",
    "visual_thread_parameters",
]
