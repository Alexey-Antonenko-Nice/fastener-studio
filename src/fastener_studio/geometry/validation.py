"""Reusable geometry checks for the first independent fastener generator.

Checks are measurement based, not construction-assumption based: they slice the
finished solid and compare the measured envelope against values derived from the
resolved dimensions. Tolerance is explicit and is never used to relax exact
domain-level parameter matching.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cadquery as cq

from ..export.step import compare_shapes, export_step, import_step
from ..domain.resolved import ResolvedFastener
from .errors import StepValidationFailure
from .hex_head import HexHeadGeometry, _ideal_corner_diameter
from .measure import measure_shape

#: Slicing and boolean operations introduce kernel-level numeric noise. Bounding
#: box extents are checked more tightly because they are analytic planes.
SLICE_TOLERANCE_MM = 5e-3
BOUNDING_TOLERANCE_MM = 1e-6
STEP_VOLUME_RELATIVE_TOLERANCE = 1e-6


def slice_extents(
    solid: Any, z_mm: float, *, thickness_mm: float = 0.002
) -> dict[str, float] | None:
    """Measure the X/Y extent of a thin horizontal slice at ``z_mm``."""

    cutter = (
        cq.Workplane("XY")
        .box(500.0, 500.0, thickness_mm, centered=(True, True, True))
        .translate((0.0, 0.0, z_mm))
        .val()
    )
    sliced = solid.intersect(cutter)
    solids = sliced.Solids()
    if not solids:
        return None
    box = solids[0].BoundingBox()
    return {
        "xlen": float(box.xlen),
        "ylen": float(box.ylen),
        "volume": float(sliced.Volume()),
    }


def _expected_diameter_at_end_chamfer(
    diameter_mm: float, end_length_mm: float, end_angle_deg: float, z_from_tip_mm: float
) -> float:
    tip_radius = diameter_mm / 2.0 - end_length_mm * math.tan(
        math.radians(end_angle_deg)
    )
    return 2.0 * (tip_radius + z_from_tip_mm * math.tan(math.radians(end_angle_deg)))


def _expected_diameter_in_transition(
    top_radius_mm: float, radius_mm: float, z_mm: float
) -> float:
    """Diameter of the under-head fillet at axial position ``z`` (z <= 0)."""

    centre_z = -radius_mm
    dy = z_mm - centre_z
    if abs(dy) > radius_mm:
        return 2.0 * top_radius_mm
    return 2.0 * (top_radius_mm + radius_mm - math.sqrt(radius_mm**2 - dy**2))


def validate_hex_head_geometry(
    geometry: HexHeadGeometry, resolved: ResolvedFastener
) -> dict[str, Any]:
    """Measure a generated solid and check the M1.4.1 geometry contract."""

    metadata = geometry.metadata
    solid = geometry.solid
    measured = measure_shape(solid)
    problems: list[str] = []

    def check(name: str, actual: float, expected: float, tolerance: float) -> None:
        if abs(actual - expected) > tolerance:
            problems.append(
                f"{name}: measured {actual:.9g} mm, expected {expected:.9g} mm "
                f"(tolerance {tolerance:g} mm)"
            )

    checks: dict[str, Any] = {}
    checks["single_valid_solid"] = measured["solid_count"] == 1 and measured["valid"]
    if not checks["single_valid_solid"]:
        problems.append(
            "expected exactly one valid solid, measured "
            f"{measured['solid_count']} solid(s) with valid={measured['valid']}"
        )
    checks["positive_volume"] = measured["volume_mm3"] > 0
    if not checks["positive_volume"]:
        problems.append("solid volume is not positive")

    length_mm = metadata["length_mm"]
    head_height_mm = metadata["head_height_mm"]
    across_flats_mm = metadata["width_across_flats_mm"]
    ideal_corner_mm = metadata["ideal_corner_diameter_mm"]
    body_diameter_mm = metadata["nominal_major_diameter_mm"]

    check("z_min", measured["bbox_mm"]["zmin"], -length_mm, BOUNDING_TOLERANCE_MM)
    check("z_max", measured["bbox_mm"]["zmax"], head_height_mm, BOUNDING_TOLERANCE_MM)
    check(
        "overall_length",
        measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"],
        length_mm + head_height_mm,
        BOUNDING_TOLERANCE_MM,
    )
    check("width_across_flats_x", measured["size_mm"][0], across_flats_mm, BOUNDING_TOLERANCE_MM)
    check("ideal_corner_extent_y", measured["size_mm"][1], ideal_corner_mm, BOUNDING_TOLERANCE_MM)
    check(
        "no_x_translation",
        (measured["bbox_mm"]["xmin"] + measured["bbox_mm"]["xmax"]) / 2.0,
        0.0,
        BOUNDING_TOLERANCE_MM,
    )
    check(
        "no_y_translation",
        (measured["bbox_mm"]["ymin"] + measured["bbox_mm"]["ymax"]) / 2.0,
        0.0,
        BOUNDING_TOLERANCE_MM,
    )
    if problems:
        # Bounding-box failures make slice forecasts meaningless; report them
        # first but continue so the caller sees every independent problem.
        pass

    # Threaded and unthreaded body envelopes.
    threaded_length = metadata["threaded_length_mm"]
    coverage = metadata["thread_coverage"]
    end_length = metadata.get("end_chamfer_length_mm") or 0.0
    if threaded_length > 0:
        # Sample inside the cylindrical part of the threaded region, after the
        # end chamfer and before the transition/shank step.
        usable_start = -length_mm + end_length
        usable_end = -length_mm + threaded_length
        if usable_end - usable_start > 0.2:
            slice_z = (usable_start + usable_end) / 2.0
            sample = slice_extents(solid, slice_z)
            if sample is None:
                problems.append(f"no material at threaded-body sample z={slice_z:.6g} mm")
            else:
                check("threaded_envelope_diameter", sample["xlen"], body_diameter_mm, SLICE_TOLERANCE_MM)
    if coverage == "partial":
        unthreaded = metadata["unthreaded_length_mm"]
        shank_diameter = metadata.get("unthreaded_diameter_mm")
        if shank_diameter is not None and unthreaded > 0:
            lower = -length_mm + threaded_length
            upper = -metadata.get("transition_radius_mm", 0.0) if metadata.get("transition_radius_mm") else 0.0
            if upper - lower > 0.2:
                slice_z = (lower + upper) / 2.0
                sample = slice_extents(solid, slice_z)
                if sample is None:
                    problems.append(
                        f"no material at unthreaded-body sample z={slice_z:.6g} mm"
                    )
                else:
                    check(
                        "unthreaded_shank_diameter",
                        sample["xlen"],
                        shank_diameter,
                        SLICE_TOLERANCE_MM,
                    )

    # Bearing feature, or the plain hexagonal bearing plane.
    bearing_diameter = metadata.get("bearing_face_diameter_mm")
    bearing_height = metadata.get("bearing_face_height_mm")
    if bearing_diameter is not None and bearing_height is not None:
        sample = slice_extents(solid, bearing_height / 2.0)
        if sample is None:
            problems.append("no material at the bearing feature sample")
        else:
            check("bearing_face_diameter", sample["xlen"], bearing_diameter, SLICE_TOLERANCE_MM)
    else:
        sample = slice_extents(solid, min(0.5 * head_height_mm, 0.25))
        if sample is not None:
            check("hexagon_at_bearing_plane", sample["xlen"], across_flats_mm, SLICE_TOLERANCE_MM)

    # Head chamfer: the top is a circle of diameter s, and the conical surface is
    # measurably present when a chamfer was requested.
    chamfer_depth = metadata.get("head_chamfer_depth_mm")
    top_sample = slice_extents(solid, head_height_mm - 0.02)
    if top_sample is not None:
        check("head_top_face_diameter", top_sample["xlen"], across_flats_mm, SLICE_TOLERANCE_MM)
    if chamfer_depth is not None:
        corner_radius = ideal_corner_mm / 2.0
        mid_radius = (corner_radius + across_flats_mm / 2.0) / 2.0
        mid_sample = slice_extents(
            solid, head_height_mm - chamfer_depth / 2.0
        )
        if mid_sample is None:
            problems.append("no material at the head chamfer sample")
        else:
            check("head_chamfer_surface", mid_sample["ylen"], 2.0 * mid_radius, SLICE_TOLERANCE_MM)

    # Under-head transition.
    transition_radius = metadata.get("transition_radius_mm")
    if transition_radius:
        top_radius = (
            metadata["unthreaded_diameter_mm"] / 2.0
            if coverage == "partial" and metadata.get("unthreaded_diameter_mm") is not None
            else body_diameter_mm / 2.0
        )
        sample_z = -transition_radius / 2.0
        sample = slice_extents(solid, sample_z)
        if sample is None:
            problems.append("no material at the under-head transition sample")
        else:
            check(
                "under_head_transition_diameter",
                sample["xlen"],
                _expected_diameter_in_transition(top_radius, transition_radius, sample_z),
                SLICE_TOLERANCE_MM,
            )

    # End chamfer.
    end_length = metadata.get("end_chamfer_length_mm")
    end_angle = metadata.get("end_chamfer_angle_deg")
    if end_length is not None and end_angle is not None:
        sample = slice_extents(solid, -length_mm + end_length / 2.0)
        if sample is None:
            problems.append("no material at the end-chamfer sample")
        else:
            check(
                "end_chamfer_diameter",
                sample["xlen"],
                _expected_diameter_at_end_chamfer(
                    body_diameter_mm, end_length, end_angle, end_length / 2.0
                ),
                SLICE_TOLERANCE_MM,
            )

    return {
        "ok": not problems,
        "problems": problems,
        "checks": checks,
        "measured": measured,
        "metadata": dict(metadata),
        "tolerances": {
            "bounding_mm": BOUNDING_TOLERANCE_MM,
            "slice_mm": SLICE_TOLERANCE_MM,
            "step_volume_relative": STEP_VOLUME_RELATIVE_TOLERANCE,
        },
    }


def validate_step_round_trip(
    solid: Any, path: Path | str
) -> dict[str, Any]:
    """Export, re-import and compare a generated solid."""

    try:
        exported = export_step(solid, path)
        reimported = import_step(exported)
    except Exception as exc:  # noqa: BLE001 - STEP failures must be structured
        raise StepValidationFailure(
            "STEP export or re-import failed.",
            details={"reason": exc.__class__.__name__},
        ) from exc
    report = compare_shapes(
        solid,
        reimported,
        bounding_tolerance_mm=BOUNDING_TOLERANCE_MM,
        volume_relative_tolerance=STEP_VOLUME_RELATIVE_TOLERANCE,
    )
    report["path"] = str(exported)
    report["size_bytes"] = exported.stat().st_size
    if not report["ok"]:
        raise StepValidationFailure(
            "STEP round-trip changed the solid beyond the accepted tolerance.",
            details={"differences": report["differences"]},
        )
    return report


__all__ = [
    "BOUNDING_TOLERANCE_MM",
    "SLICE_TOLERANCE_MM",
    "STEP_VOLUME_RELATIVE_TOLERANCE",
    "slice_extents",
    "validate_hex_head_geometry",
    "validate_step_round_trip",
]
