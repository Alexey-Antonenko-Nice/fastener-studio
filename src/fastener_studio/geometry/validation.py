"""Reusable geometry checks for the first independent fastener generator.

Checks are measurement based, not construction-assumption based: they slice the
finished solid and compare the measured envelope against values derived from the
resolved dimensions. Tolerance is explicit and is never used to relax exact
domain-level parameter matching.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cadquery as cq

from ..export.step import compare_shapes, export_step, import_step
from ..domain.resolved import ResolvedFastener
from .errors import StepValidationFailure
from .measure import measure_shape

if TYPE_CHECKING:
    from .hex_head import HexHeadGeometry

#: Slicing and boolean operations introduce kernel-level numeric noise. Bounding
#: box extents are checked more tightly because they are analytic planes.
SLICE_TOLERANCE_MM = 5e-3
BOUNDING_TOLERANCE_MM = 1e-6
STEP_VOLUME_RELATIVE_TOLERANCE = 1e-6
ANALYTICAL_VOLUME_RELATIVE_TOLERANCE = 1e-6
MIN_WALL_EPSILON_MM = 1e-6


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


def cylindrical_bands(solid: Any) -> list[dict[str, float]]:
    """Return cylindrical faces as radius / axial-centre bands.

    Root and crest faces of the visual annular profile are true B-rep cylinders;
    measuring them is independent of the generator's planned positions.
    """

    bands: list[dict[str, float]] = []
    for face in solid.Faces():
        if face.geomType() != "CYLINDER":
            continue
        try:
            radius = float(face._geomAdaptor().Cylinder().Radius())
        except Exception:  # noqa: BLE001 - non-cylindrical adaptor shape
            continue
        box = face.BoundingBox()
        bands.append(
            {
                "radius_mm": radius,
                "z_center_mm": (box.zmin + box.zmax) / 2.0,
                "z_min_mm": box.zmin,
                "z_max_mm": box.zmax,
                "z_length_mm": box.zlen,
            }
        )
    return bands


def conical_bands(solid: Any) -> list[dict[str, float]]:
    """Return conical faces as axial bands, used to check visual flanks."""

    bands: list[dict[str, float]] = []
    for face in solid.Faces():
        if face.geomType() != "CONE":
            continue
        box = face.BoundingBox()
        bands.append(
            {
                "z_center_mm": (box.zmin + box.zmax) / 2.0,
                "z_min_mm": box.zmin,
                "z_max_mm": box.zmax,
                "z_length_mm": box.zlen,
            }
        )
    return bands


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


def validate_external_body(solid: Any, metadata: Any) -> list[str]:
    """Validate head-agnostic body and external-thread geometry.

    The function reads only body/thread metadata and actual B-rep geometry; the
    caller remains responsible for head bounding boxes and head-only features.
    It returns the list of measured problems.
    """

    problems: list[str] = []

    def check(name: str, actual: float, expected: float, tolerance: float) -> None:
        if abs(actual - expected) > tolerance:
            problems.append(
                f"{name}: measured {actual:.9g} mm, expected {expected:.9g} mm "
                f"(tolerance {tolerance:g} mm)"
            )

    length_mm = metadata["length_mm"]
    body_diameter_mm = metadata["nominal_major_diameter_mm"]

    # Threaded and unthreaded body envelopes.
    threaded_length = metadata["threaded_length_mm"]
    coverage = metadata["thread_coverage"]
    end_length = metadata.get("end_chamfer_length_mm") or 0.0
    representation = metadata["thread_representation"]
    if representation == "visual":
        pitch_mm = metadata["pitch_mm"]
        root_diameter = metadata["visual_root_diameter_mm"]
        root_radius = root_diameter / 2.0
        roots = sorted(
            (
                band
                for band in cylindrical_bands(solid)
                if abs(band["radius_mm"] - root_radius) <= 1e-6
            ),
            key=lambda band: band["z_center_mm"],
        )
        expected_count = metadata["visual_groove_count"]
        if len(roots) != expected_count:
            problems.append(
                f"visual groove count: measured {len(roots)} root bands, "
                f"expected {expected_count}"
            )
        region_start = metadata["visual_region_start_mm"]
        region_end = metadata["visual_region_end_mm"]
        for band in roots:
            if (
                band["z_min_mm"] < region_start - 1e-6
                or band["z_max_mm"] > region_end + 1e-6
            ):
                problems.append(
                    "visual root band extends outside the permitted visual region"
                )
        flank_bands = [
            band
            for band in conical_bands(solid)
            if band["z_max_mm"] > region_start + 1e-6
            and band["z_min_mm"] < region_end - 1e-6
        ]
        expected_flanks = 2 * expected_count
        if len(flank_bands) != expected_flanks:
            problems.append(
                f"visual groove flank count: measured {len(flank_bands)} cone bands, "
                f"expected {expected_flanks}"
            )
        for band in flank_bands:
            if (
                band["z_min_mm"] < region_start - 1e-6
                or band["z_max_mm"] > region_end + 1e-6
            ):
                problems.append(
                    "visual groove flank extends outside the permitted visual region"
                )
        if roots:
            first_center = roots[0]["z_center_mm"]
            last_center = roots[-1]["z_center_mm"]
            check(
                "visual_first_groove_position",
                first_center,
                metadata["visual_first_groove_center_mm"],
                1e-3,
            )
            check(
                "visual_last_groove_position",
                last_center,
                metadata["visual_last_groove_center_mm"],
                1e-3,
            )
            for index, band in enumerate(roots):
                expected_center = first_center + index * pitch_mm
                check(
                    f"visual_groove_pitch_{index}",
                    band["z_center_mm"],
                    expected_center,
                    1e-3,
                )
                check(
                    f"visual_groove_root_{index}",
                    band["radius_mm"] * 2.0,
                    root_diameter,
                    1e-6,
                )
            for center in (first_center, last_center):
                if not (region_start - 1e-6 <= center <= region_end + 1e-6):
                    problems.append(
                        f"visual groove center {center:.6g} mm is outside the "
                        "permitted visual region"
                    )
            crest_center = first_center - pitch_mm / 2.0
            crest_sample = slice_extents(solid, crest_center)
            if crest_sample is None:
                problems.append("no material at the visual crest sample")
            else:
                check(
                    "visual_crest_diameter",
                    crest_sample["xlen"],
                    body_diameter_mm,
                    SLICE_TOLERANCE_MM,
                )
            root_sample = slice_extents(solid, first_center)
            if root_sample is None:
                problems.append("no material at the visual root sample")
            else:
                check(
                    "visual_root_diameter",
                    root_sample["xlen"],
                    root_diameter,
                    SLICE_TOLERANCE_MM,
                )
    elif threaded_length > 0:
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

    return problems


def validate_hex_head_geometry(
    geometry: "HexHeadGeometry", resolved: ResolvedFastener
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
    flange_diameter_mm = metadata.get("flange_diameter_mm")
    flange_thickness_mm = metadata.get("flange_thickness_mm")
    flanged = flange_diameter_mm is not None
    head_x_extent = flange_diameter_mm if flanged else across_flats_mm
    head_y_extent = flange_diameter_mm if flanged else ideal_corner_mm

    check("z_min", measured["bbox_mm"]["zmin"], -length_mm, BOUNDING_TOLERANCE_MM)
    check("z_max", measured["bbox_mm"]["zmax"], head_height_mm, BOUNDING_TOLERANCE_MM)
    check(
        "overall_length",
        measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"],
        length_mm + head_height_mm,
        BOUNDING_TOLERANCE_MM,
    )
    check("width_across_flats_x", measured["size_mm"][0], head_x_extent, BOUNDING_TOLERANCE_MM)
    check("ideal_corner_extent_y", measured["size_mm"][1], head_y_extent, BOUNDING_TOLERANCE_MM)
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

    problems.extend(validate_external_body(solid, metadata))

    # Bearing feature, or the plain hexagonal bearing plane.
    bearing_diameter = metadata.get("bearing_face_diameter_mm")
    bearing_height = metadata.get("bearing_face_height_mm")
    flange_upper_angle = metadata.get("flange_upper_angle_deg")
    cone_flat_z = metadata.get("flange_cone_flat_intersection_z_mm")
    if bearing_diameter is None or bearing_height is None:
        if flanged and flange_upper_angle and cone_flat_z is not None:
            sample_z = cone_flat_z + min(
                (head_height_mm - cone_flat_z) / 2.0, 0.20
            )
        else:
            sample_z = (
                flange_thickness_mm + min((head_height_mm - flange_thickness_mm) / 2.0, 0.25)
                if flanged
                else min(0.5 * head_height_mm, 0.25)
            )
        sample = slice_extents(solid, sample_z)
        if sample is not None:
            check("hexagon_at_bearing_plane", sample["xlen"], across_flats_mm, SLICE_TOLERANCE_MM)

    if flanged:
        assert flange_thickness_mm is not None and flange_diameter_mm is not None
        flange_sample = slice_extents(solid, flange_thickness_mm / 2.0)
        if flange_sample is None:
            problems.append("no material at the flange mid-thickness sample")
        else:
            check("flange_diameter_x", flange_sample["xlen"], flange_diameter_mm, SLICE_TOLERANCE_MM)
            check("flange_diameter_y", flange_sample["ylen"], flange_diameter_mm, SLICE_TOLERANCE_MM)
        bearing_sample = slice_extents(solid, 0.001)
        if bearing_sample is None:
            problems.append("no material at the flange bearing plane")
        else:
            check("flange_bearing_diameter", bearing_sample["xlen"], flange_diameter_mm, SLICE_TOLERANCE_MM)
        z_faces = [
            face.Area()
            for face in solid.Faces()
            if face.geomType() == "PLANE"
            and abs(face.BoundingBox().zmin) <= 1e-6
            and abs(face.BoundingBox().zmax) <= 1e-6
        ]
        if not z_faces:
            problems.append("flange does not expose a planar lower bearing face")
        if flange_upper_angle and flange_upper_angle > 0:
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            from OCP.GeomAbs import GeomAbs_SurfaceType

            cone_faces = []
            for face in solid.Faces():
                adaptor = BRepAdaptor_Surface(face.wrapped)
                if adaptor.GetType() != GeomAbs_SurfaceType.GeomAbs_Cone:
                    continue
                box = face.BoundingBox()
                if box.zmin >= flange_thickness_mm - 1e-5 and box.zmax <= head_height_mm + 1e-5:
                    cone_faces.append(abs(math.degrees(adaptor.Cone().SemiAngle())))
            expected_semi_angle = 90.0 - flange_upper_angle
            if not cone_faces:
                problems.append("conical flange surface was not found")
            else:
                check(
                    "flange_upper_cone_semi_angle_deg",
                    max(cone_faces),
                    expected_semi_angle,
                    0.5,
                )
        else:
            shoulder_sample = slice_extents(solid, flange_thickness_mm - 0.02)
            if shoulder_sample is None:
                problems.append("no material at the flange upper shoulder")
            else:
                check("flange_shoulder_diameter", shoulder_sample["xlen"], flange_diameter_mm, SLICE_TOLERANCE_MM)
            top_faces = [
                face.Area()
                for face in solid.Faces()
                if face.geomType() == "PLANE"
                and abs(face.BoundingBox().zmin - flange_thickness_mm) <= 1e-6
                and abs(face.BoundingBox().zmax - flange_thickness_mm) <= 1e-6
            ]
            if not top_faces:
                problems.append("flange does not expose a planar upper shoulder")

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


def inner_section_extents(
    solid: Any, z_mm: float, *, thickness_mm: float = 0.002
) -> dict[str, float] | None:
    """Measure the inner cavity extents of a horizontal slice.

    Returns the inner-wire bounding box for the first planar section face that
    contains a hole. This is independent of the socket metadata and exposes a
    missing/filled/through-going socket.

    The 0.002 mm slab is cut at the lower of its two planar faces, so a cavity
    measurement corresponds to approximately ``z_mm - 0.001``. Callers comparing
    conical geometry against a theoretical section must account for that offset
    or use a tolerance larger than it.
    """

    cutter = (
        cq.Workplane("XY")
        .box(500.0, 500.0, thickness_mm, centered=(True, True, True))
        .translate((0.0, 0.0, z_mm))
        .val()
    )
    sliced = solid.intersect(cutter)
    for face in sliced.Faces():
        if face.geomType() != "PLANE":
            continue
        inner = face.innerWires()
        if not inner:
            continue
        box = inner[0].BoundingBox()
        return {
            "xlen": float(box.xlen),
            "ylen": float(box.ylen),
            "xmin": float(box.xmin),
            "xmax": float(box.xmax),
            "ymin": float(box.ymin),
            "ymax": float(box.ymax),
        }
    return None


def validate_button_head_geometry(
    geometry: Any, resolved: ResolvedFastener
) -> dict[str, Any]:
    """Validate the actual rounded button-head B-rep."""

    metadata = geometry.metadata
    solid = geometry.solid
    measured = measure_shape(solid)
    problems: list[str] = validate_external_body(solid, metadata)

    def check(name: str, actual: float, expected: float, tolerance: float) -> None:
        if abs(actual - expected) > tolerance:
            problems.append(
                f"{name}: measured {actual:.9g} mm, expected {expected:.9g} mm "
                f"(tolerance {tolerance:g} mm)"
            )

    length_mm = metadata["length_mm"]
    head_height_mm = metadata["head_height_mm"]
    head_diameter_mm = metadata["head_diameter_mm"]
    rim_height_mm = metadata["button_rim_height_mm"]
    plateau_diameter_mm = metadata["head_top_plateau_diameter_mm"]
    socket_waf = metadata["socket_width_across_flats_mm"]
    socket_corner = metadata["socket_width_across_corners_mm"]
    socket_depth = metadata["socket_depth_mm"]
    socket_bottom = metadata["socket_bottom_z_mm"]
    entrance_diameter = metadata.get("socket_entrance_chamfer_diameter_mm")
    entrance_depth = metadata.get("socket_entrance_chamfer_depth_mm")
    head_radius = head_diameter_mm / 2.0
    plateau_radius = plateau_diameter_mm / 2.0
    flanged = metadata.get("head_geometry") == "flanged_button"
    flange_diameter = metadata.get("flange_diameter_mm")
    flange_thickness = metadata.get("flange_thickness_mm")
    envelope_diameter = flange_diameter if flanged and flange_diameter is not None else head_diameter_mm
    collar_thickness = flange_thickness if flanged and flange_thickness is not None else 0.0
    crown_start = collar_thickness + rim_height_mm

    check("z_max_head", measured["bbox_mm"]["zmax"], head_height_mm, BOUNDING_TOLERANCE_MM)
    check(
        "overall_length",
        measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"],
        length_mm + head_height_mm,
        BOUNDING_TOLERANCE_MM,
    )
    check("maximum_head_or_collar_diameter_x", measured["size_mm"][0], envelope_diameter, BOUNDING_TOLERANCE_MM)
    check("maximum_head_or_collar_diameter_y", measured["size_mm"][1], envelope_diameter, BOUNDING_TOLERANCE_MM)
    check("no_x_translation", (measured["bbox_mm"]["xmin"] + measured["bbox_mm"]["xmax"]) / 2.0, 0.0, BOUNDING_TOLERANCE_MM)
    check("no_y_translation", (measured["bbox_mm"]["ymin"] + measured["bbox_mm"]["ymax"]) / 2.0, 0.0, BOUNDING_TOLERANCE_MM)

    # Integral collar: planar bearing face, cylindrical outside and planar
    # upper annulus under the rounded head.
    if flanged:
        collar_sample = slice_extents(solid, collar_thickness / 2.0)
        if collar_sample is None:
            problems.append("no material at the integral collar sample")
        else:
            check("flange_diameter_x", collar_sample["xlen"], flange_diameter, SLICE_TOLERANCE_MM)
            check("flange_diameter_y", collar_sample["ylen"], flange_diameter, SLICE_TOLERANCE_MM)
        if flange_diameter is not None and flange_diameter <= head_diameter_mm:
            problems.append("flange diameter does not exceed the rounded crown diameter")

    # Short cylindrical rim above the bearing face or collar.
    rim_sample = slice_extents(solid, collar_thickness + rim_height_mm / 2.0)
    if rim_sample is None:
        problems.append("no material at the button-head rim sample")
    else:
        check("button_rim_diameter", rim_sample["xlen"], head_diameter_mm, SLICE_TOLERANCE_MM)
        check("button_rim_diameter_y", rim_sample["ylen"], head_diameter_mm, SLICE_TOLERANCE_MM)

    # Analytical crown sample, independent of the construction point list.
    t = 0.5
    crown_z = crown_start + (head_height_mm - crown_start) * t
    crown_sample = slice_extents(solid, crown_z)
    expected_crown_diameter = 2.0 * (
        plateau_radius
        + (head_radius - plateau_radius) * math.sqrt(max(0.0, 1.0 - t * t))
    )
    if crown_sample is None:
        problems.append("no material at the button crown sample")
    else:
        check("button_crown_diameter", crown_sample["xlen"], expected_crown_diameter, SLICE_TOLERANCE_MM)
        check("button_crown_diameter_y", crown_sample["ylen"], expected_crown_diameter, SLICE_TOLERANCE_MM)

    # Flat top plateau surrounds the socket opening. Measure the actual planar
    # top face envelope; a thin slice would include the adjacent crown slope.
    top_faces = [
        face
        for face in solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin - head_height_mm) <= 1e-6
        and abs(face.BoundingBox().zmax - head_height_mm) <= 1e-6
    ]
    if not top_faces:
        problems.append("no planar top plateau face")
    else:
        top_box = max((face.BoundingBox() for face in top_faces), key=lambda box: box.xlen)
        check("head_top_plateau_diameter", top_box.xlen, plateau_diameter_mm, 1e-6)
        check("head_top_plateau_diameter_y", top_box.ylen, plateau_diameter_mm, 1e-6)

    inner = inner_section_extents(solid, socket_bottom + socket_depth / 2.0)
    if inner is None:
        problems.append("no internal socket cavity at mid-depth")
    else:
        check("socket_width_across_flats", inner["xlen"], socket_waf, SLICE_TOLERANCE_MM)
        check("socket_width_across_corners", inner["ylen"], socket_corner, SLICE_TOLERANCE_MM)
        check("socket_orientation_x_center", (inner["xmin"] + inner["xmax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        check("socket_orientation_y_center", (inner["ymin"] + inner["ymax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        if inner["ylen"] <= inner["xlen"]:
            problems.append("socket section is not oriented with its across-corners extent on Y")
    if inner_section_extents(solid, socket_bottom + 0.05) is None:
        problems.append("socket cavity is missing above its nominal bottom")
    if inner_section_extents(solid, socket_bottom - 0.05) is not None:
        problems.append("socket cavity continues below the nominal flat bottom")
    if socket_bottom <= 0:
        problems.append("socket bottom is not above the bearing plane")
    if socket_corner / 2.0 >= plateau_radius:
        problems.append("socket corners reach or exceed the top plateau radius")
    if metadata.get("minimum_remaining_wall_mm", 0.0) <= MIN_WALL_EPSILON_MM:
        problems.append("minimum remaining socket/crown wall is not positive")

    # Analytical tangency: the crown normal is radial at the rim and axial at
    # the plateau, matching the adjacent cylinder and top plane.
    crown_faces = [face for face in solid.Faces() if face.geomType() == "REVOLUTION"]
    if len(crown_faces) != 1:
        problems.append(f"expected one continuous crown face, got {len(crown_faces)}")
    else:
        crown = crown_faces[0]
        rim_normal = crown.normalAt(cq.Vector(head_radius, 0.0, crown_start))
        plateau_normal = crown.normalAt(cq.Vector(plateau_radius, 0.0, head_height_mm))
        if rim_normal.x < 1.0 - 1e-6 or abs(rim_normal.z) > 1e-6:
            problems.append("crown is not tangent to the cylindrical rim")
        if plateau_normal.z < 1.0 - 1e-6 or abs(plateau_normal.x) > 1e-6:
            problems.append("crown is not tangent to the flat plateau")

    if entrance_diameter is not None and entrance_depth is not None:
        top_inner = inner_section_extents(solid, head_height_mm - 0.001)
        if top_inner is None:
            problems.append("no socket cavity at the entrance opening")
        else:
            check("socket_entrance_opening", top_inner["xlen"], entrance_diameter, 0.02)
        entrance_base = inner_section_extents(solid, head_height_mm - entrance_depth - 0.01)
        if entrance_base is None:
            problems.append("no socket cavity below the entrance chamfer")
        else:
            check("socket_entrance_termination", entrance_base["xlen"], socket_waf, SLICE_TOLERANCE_MM)
        if entrance_diameter >= plateau_diameter_mm:
            problems.append("socket entrance reaches or exceeds the top plateau diameter")

    return {
        "ok": not problems,
        "problems": problems,
        "measured": measured,
        "metadata": dict(metadata),
        "tolerances": {"bounding_mm": BOUNDING_TOLERANCE_MM, "slice_mm": SLICE_TOLERANCE_MM},
    }


def validate_socket_head_geometry(
    geometry: Any, resolved: ResolvedFastener
) -> dict[str, Any]:
    """Validate a cylindrical socket-head geometry from actual B-rep measurements."""

    metadata = geometry.metadata
    solid = geometry.solid
    measured = measure_shape(solid)
    problems: list[str] = validate_external_body(solid, metadata)

    def check(name: str, actual: float, expected: float, tolerance: float) -> None:
        if abs(actual - expected) > tolerance:
            problems.append(
                f"{name}: measured {actual:.9g} mm, expected {expected:.9g} mm "
                f"(tolerance {tolerance:g} mm)"
            )

    length_mm = metadata["length_mm"]
    head_height_mm = metadata["head_height_mm"]
    head_diameter_mm = metadata["head_diameter_mm"]
    socket_waf = metadata["socket_width_across_flats_mm"]
    socket_corner = metadata["socket_width_across_corners_mm"]
    socket_depth = metadata["socket_depth_mm"]
    head_radius = head_diameter_mm / 2.0
    corner_radius = socket_corner / 2.0
    socket_bottom = metadata["socket_bottom_z_mm"]
    top_radial = metadata.get("head_top_chamfer_radial_mm")
    lower_radial = metadata.get("head_lower_chamfer_radial_mm")
    lower_axial = metadata.get("head_lower_chamfer_axial_mm")
    entrance_diameter = metadata.get("socket_entrance_chamfer_diameter_mm")
    entrance_depth = metadata.get("socket_entrance_chamfer_depth_mm")

    check("z_max_head", measured["bbox_mm"]["zmax"], head_height_mm, BOUNDING_TOLERANCE_MM)
    check(
        "overall_length",
        measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"],
        length_mm + head_height_mm,
        BOUNDING_TOLERANCE_MM,
    )
    check("head_diameter_x", measured["size_mm"][0], head_diameter_mm, BOUNDING_TOLERANCE_MM)
    check("head_diameter_y", measured["size_mm"][1], head_diameter_mm, BOUNDING_TOLERANCE_MM)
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

    # Outer head must still be cylindrical away from the chamfers and socket.
    head_sample_z = max((lower_axial or 0.0) + 0.1, head_height_mm * 0.4)
    head_sample = slice_extents(solid, head_sample_z)
    if head_sample is None:
        problems.append("no material at the cylindrical head sample")
    else:
        check("cylindrical_head_diameter", head_sample["xlen"], head_diameter_mm, SLICE_TOLERANCE_MM)
        check("cylindrical_head_diameter_y", head_sample["ylen"], head_diameter_mm, SLICE_TOLERANCE_MM)

    # Socket cavity at mid-depth: across flats along X, ideal corner extent along Y.
    inner = inner_section_extents(solid, socket_bottom + socket_depth / 2.0)
    if inner is None:
        problems.append("no internal socket cavity at mid-depth")
    else:
        check("socket_width_across_flats", inner["xlen"], socket_waf, SLICE_TOLERANCE_MM)
        check("socket_width_across_corners", inner["ylen"], socket_corner, SLICE_TOLERANCE_MM)
        check("socket_orientation_x_center", (inner["xmin"] + inner["xmax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        check("socket_orientation_y_center", (inner["ymin"] + inner["ymax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        if inner["ylen"] <= inner["xlen"]:
            problems.append("socket section is not oriented with its across-corners extent on Y")
        if corner_radius >= head_radius:
            problems.append("socket corner circle reaches or exceeds the head outer radius")

    # Closed planar bottom: cavity above, material below.
    if inner_section_extents(solid, socket_bottom + 0.05) is None:
        problems.append("socket cavity is missing above its nominal bottom")
    if inner_section_extents(solid, socket_bottom - 0.05) is not None:
        problems.append("socket cavity continues below the nominal flat bottom")

    # Top face and optional external top chamfer.
    top_radius = head_radius - (top_radial or 0.0)
    top_slice = slice_extents(solid, head_height_mm - 0.001)
    if top_slice is not None:
        check("head_top_face_diameter", top_slice["xlen"], 2.0 * top_radius, 0.01)
    if top_radial is not None:
        mid_top = slice_extents(solid, head_height_mm - (metadata.get("head_top_chamfer_axial_mm") or 0.0) / 2.0)
        if mid_top is None:
            problems.append("no material at the top head chamfer sample")
        else:
            if mid_top["xlen"] >= head_diameter_mm - 1e-6:
                problems.append("top head chamfer is not visibly reducing the head diameter")

    # Lower head chamfer / bearing-region envelope.
    if lower_radial is not None and lower_axial is not None:
        lower_slice = slice_extents(solid, lower_axial / 2.0)
        if lower_slice is None:
            problems.append("no material at the lower head chamfer sample")
        else:
            expected_radius = (head_radius - lower_radial) + lower_radial * 0.5
            check("lower_head_chamfer_diameter", lower_slice["xlen"], 2.0 * expected_radius, SLICE_TOLERANCE_MM)
            if lower_slice["xlen"] >= head_diameter_mm - 1e-6:
                problems.append("lower head chamfer is not visibly reducing the bearing-region diameter")

    # Optional socket entrance chamfer.
    if entrance_diameter is not None and entrance_depth is not None:
        entrance_inner = inner_section_extents(solid, head_height_mm - 0.001)
        if entrance_inner is None:
            problems.append("no socket cavity at the entrance-chamfer sample")
        else:
            check(
                "socket_entrance_opening",
                entrance_inner["xlen"],
                entrance_diameter,
                0.02,
            )
        entrance_base = inner_section_extents(
            solid, head_height_mm - entrance_depth - 0.01
        )
        if entrance_base is None:
            problems.append("no socket cavity below the entrance chamfer")
        else:
            check(
                "socket_entrance_termination",
                entrance_base["xlen"],
                socket_waf,
                SLICE_TOLERANCE_MM,
            )
        entrance_mid = inner_section_extents(
            solid, head_height_mm - entrance_depth / 2.0
        )
        if entrance_mid is None:
            problems.append("no socket cavity at the entrance-chamfer midpoint")
        elif entrance_mid["xlen"] <= socket_waf + 1e-4:
            problems.append("socket entrance chamfer is not widening the cavity")
        entrance_cones = [
            band
            for band in conical_bands(solid)
            if band["z_min_mm"] >= head_height_mm - entrance_depth - 0.01
            and band["z_max_mm"] <= head_height_mm + 0.01
        ]
        if not entrance_cones:
            problems.append("no conical B-rep surface for the socket entrance chamfer")
        if entrance_diameter >= head_diameter_mm:
            problems.append("socket entrance opening reaches the external head envelope")

    # Check actual material at axial positions where the socket and an external
    # chamfer could interact. Both surfaces are linear between these samples.
    for z_mm in (
        socket_bottom + 0.05,
        head_height_mm - (entrance_depth or 0.0) / 2.0 if entrance_depth is not None else head_height_mm - 0.05,
        head_height_mm - 0.001,
    ):
        if z_mm <= socket_bottom or z_mm >= head_height_mm:
            continue
        outer = slice_extents(solid, z_mm)
        inner = inner_section_extents(solid, z_mm)
        if outer is None or inner is None:
            continue
        clearance_x = (outer["xlen"] - inner["xlen"]) / 2.0
        clearance_y = (outer["ylen"] - inner["ylen"]) / 2.0
        if min(clearance_x, clearance_y) <= MIN_WALL_EPSILON_MM:
            problems.append(f"non-positive remaining head wall at z={z_mm:.6g} mm")
    if metadata.get("minimum_remaining_wall_mm") is not None and metadata["minimum_remaining_wall_mm"] <= MIN_WALL_EPSILON_MM:
        problems.append("analytical remaining-wall clearance is not positive")

    # Remaining material under the socket and in the wall.
    if socket_bottom <= 0:
        problems.append("socket bottom does not leave positive material below it")
    if head_radius - corner_radius <= MIN_WALL_EPSILON_MM:
        problems.append("socket leaves no positive radial wall")
    if top_radius - (entrance_diameter or socket_corner) / 2.0 <= MIN_WALL_EPSILON_MM:
        problems.append("socket leaves no positive head-top rim")

    return {
        "ok": not problems,
        "problems": problems,
        "measured": measured,
        "metadata": dict(metadata),
        "tolerances": {
            "bounding_mm": BOUNDING_TOLERANCE_MM,
            "slice_mm": SLICE_TOLERANCE_MM,
            "step_volume_relative": STEP_VOLUME_RELATIVE_TOLERANCE,
        },
    }


def validate_washer_geometry(geometry: Any, resolved: ResolvedFastener) -> dict[str, Any]:
    """Validate a plain washer from actual B-rep measurements."""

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

    outer = metadata["outer_diameter_mm"]
    inner = metadata["inner_diameter_mm"]
    thickness = metadata["thickness_mm"]
    analytical = math.pi * thickness * (outer**2 - inner**2) / 4.0

    check("z_min", measured["bbox_mm"]["zmin"], 0.0, BOUNDING_TOLERANCE_MM)
    check("z_max", measured["bbox_mm"]["zmax"], thickness, BOUNDING_TOLERANCE_MM)
    check("thickness", measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"], thickness, BOUNDING_TOLERANCE_MM)
    check("outer_diameter_x", measured["size_mm"][0], outer, BOUNDING_TOLERANCE_MM)
    check("outer_diameter_y", measured["size_mm"][1], outer, BOUNDING_TOLERANCE_MM)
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

    middle = slice_extents(solid, thickness / 2.0)
    if middle is None:
        problems.append("no material at the washer mid-thickness sample")
    else:
        check("outer_diameter_mid_slice", middle["xlen"], outer, SLICE_TOLERANCE_MM)
        check("outer_diameter_mid_slice_y", middle["ylen"], outer, SLICE_TOLERANCE_MM)

    cavity = inner_section_extents(solid, thickness / 2.0)
    if cavity is None:
        problems.append("washer bore is filled or missing")
    else:
        check("inner_diameter", cavity["xlen"], inner, SLICE_TOLERANCE_MM)
        check("inner_diameter_y", cavity["ylen"], inner, SLICE_TOLERANCE_MM)
        check("bore_concentric_x", (cavity["xmin"] + cavity["xmax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        check("bore_concentric_y", (cavity["ymin"] + cavity["ymax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)

    bands = cylindrical_bands(solid)
    radii = sorted({round(band["radius_mm"], 6) for band in bands})
    expected_radii = sorted({round(outer / 2.0, 6), round(inner / 2.0, 6)})
    if radii != expected_radii:
        problems.append(f"cylindrical face radii: measured {radii}, expected {expected_radii}")
    for band in bands:
        check("cylindrical_band_thickness", band["z_length_mm"], thickness, SLICE_TOLERANCE_MM)

    planar_at_ends = 0
    for face in solid.Faces():
        if face.geomType() != "PLANE":
            continue
        box = face.BoundingBox()
        if abs(box.zmin) <= BOUNDING_TOLERANCE_MM and abs(box.zmax) <= BOUNDING_TOLERANCE_MM:
            planar_at_ends += 1
        elif abs(box.zmin - thickness) <= BOUNDING_TOLERANCE_MM and abs(box.zmax - thickness) <= BOUNDING_TOLERANCE_MM:
            planar_at_ends += 1
    if planar_at_ends < 2:
        problems.append("washer does not expose two planar bearing faces")

    if abs(measured["volume_mm3"] - analytical) > ANALYTICAL_VOLUME_RELATIVE_TOLERANCE * analytical:
        problems.append(
            f"analytical volume: measured {measured['volume_mm3']:.9g} mm3, "
            f"expected {analytical:.9g} mm3"
        )

    return {
        "ok": not problems,
        "problems": problems,
        "checks": checks,
        "measured": measured,
        "metadata": dict(metadata),
        "analytical_volume_mm3": analytical,
        "tolerances": {
            "bounding_mm": BOUNDING_TOLERANCE_MM,
            "slice_mm": SLICE_TOLERANCE_MM,
            "analytical_volume_relative": ANALYTICAL_VOLUME_RELATIVE_TOLERANCE,
        },
    }


def validate_hex_nut_geometry(geometry: Any, resolved: ResolvedFastener) -> dict[str, Any]:
    """Validate a hexagonal nut from actual B-rep measurements."""

    metadata = geometry.metadata
    solid = geometry.solid
    measured = measure_shape(solid)
    problems: list[str] = []

    def check(name: str, actual: float, expected: float, tolerance: float) -> None:
        if abs(actual - expected) > tolerance:
            problems.append(f"{name}: measured {actual:.9g} mm, expected {expected:.9g} mm (tolerance {tolerance:g} mm)")

    checks: dict[str, Any] = {}
    checks["single_valid_solid"] = measured["solid_count"] == 1 and measured["valid"]
    if not checks["single_valid_solid"]:
        problems.append("expected exactly one valid solid")
    checks["positive_volume"] = measured["volume_mm3"] > 0
    if not checks["positive_volume"]:
        problems.append("solid volume is not positive")

    s = metadata["width_across_flats_mm"]; m = metadata["nut_height_mm"]; d = metadata["nominal_major_diameter_mm"]; d1 = metadata["basic_internal_minor_diameter_mm"]
    corner = 2.0 * s / math.sqrt(3.0)
    flange_diameter = metadata.get("flange_diameter_mm")
    flange_thickness = metadata.get("flange_thickness_mm")
    flange_angle = metadata.get("flange_upper_angle_deg")
    flanged = flange_diameter is not None
    head_x = flange_diameter if flanged else s
    head_y = flange_diameter if flanged else corner
    check("z_min", measured["bbox_mm"]["zmin"], 0.0, BOUNDING_TOLERANCE_MM)
    check("z_max", measured["bbox_mm"]["zmax"], m, BOUNDING_TOLERANCE_MM)
    check("height", measured["bbox_mm"]["zmax"] - measured["bbox_mm"]["zmin"], m, BOUNDING_TOLERANCE_MM)
    check("width_across_flats", measured["size_mm"][0], head_x, BOUNDING_TOLERANCE_MM)
    check("ideal_corner_diameter", measured["size_mm"][1], head_y, BOUNDING_TOLERANCE_MM)
    check("no_x_translation", (measured["bbox_mm"]["xmin"] + measured["bbox_mm"]["xmax"]) / 2.0, 0.0, BOUNDING_TOLERANCE_MM)
    check("no_y_translation", (measured["bbox_mm"]["ymin"] + measured["bbox_mm"]["ymax"]) / 2.0, 0.0, BOUNDING_TOLERANCE_MM)


    if flanged:
        assert flange_diameter is not None and flange_thickness is not None
        flange_sample = slice_extents(solid, flange_thickness / 2.0)
        if flange_sample is None:
            problems.append("no material at the flange rim sample")
        else:
            check("flange_diameter_x", flange_sample["xlen"], flange_diameter, SLICE_TOLERANCE_MM)
            check("flange_diameter_y", flange_sample["ylen"], flange_diameter, SLICE_TOLERANCE_MM)
        bearing_sample = slice_extents(solid, 0.001)
        if bearing_sample is None:
            problems.append("no material at the flange bearing plane")
        else:
            check("flange_bearing_diameter", bearing_sample["xlen"], flange_diameter, SLICE_TOLERANCE_MM)
        bearing_faces = [
            face for face in solid.Faces()
            if face.geomType() == "PLANE"
            and abs(face.BoundingBox().zmin) <= 1e-6
            and abs(face.BoundingBox().zmax) <= 1e-6
        ]
        if not bearing_faces:
            problems.append("flange does not expose a planar lower bearing face")
        cone_flat = metadata.get("flange_cone_flat_intersection_z_mm")
        if flange_angle == 0:
            shoulder_sample = slice_extents(solid, flange_thickness - 0.02)
            if shoulder_sample is not None:
                check("flange_shoulder_diameter", shoulder_sample["xlen"], flange_diameter, SLICE_TOLERANCE_MM)
        else:
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            from OCP.GeomAbs import GeomAbs_SurfaceType

            cone_faces = []
            for face in solid.Faces():
                adaptor = BRepAdaptor_Surface(face.wrapped)
                if adaptor.GetType() != GeomAbs_SurfaceType.GeomAbs_Cone:
                    continue
                box = face.BoundingBox()
                if (
                    abs(box.zmin - flange_thickness) <= 1e-4
                    and box.zmax <= m + 1e-5
                    and box.xlen > s / 2.0
                ):
                    cone_faces.append(abs(math.degrees(adaptor.Cone().SemiAngle())))
            if not cone_faces:
                problems.append("conical nut flange surface was not found")
            else:
                check("flange_upper_cone_semi_angle_deg", max(cone_faces), 90.0 - flange_angle, 0.5)
        if cone_flat is not None:
            hex_sample = slice_extents(solid, cone_flat + 0.15)
            if hex_sample is not None:
                check("hexagon_above_flange", hex_sample["xlen"], s, SLICE_TOLERANCE_MM)
        effective = metadata.get("effective_wrenching_height_mm")
        if effective is not None:
            checks["effective_wrenching_height_positive"] = effective > 0
            if effective <= 0:
                problems.append("effective wrenching height is not positive")

    visual = metadata["thread_representation"] == "visual"
    if visual:
        required_visual = (
            "visual_bore_max_diameter_mm", "visual_bore_min_diameter_mm",
            "visual_region_start_mm", "visual_region_end_mm",
            "visual_groove_count", "visual_groove_pitch_mm",
        )
        if any(metadata.get(key) is None for key in required_visual):
            problems.append("visual thread metadata is incomplete")
            visual = False
    if not visual:
        inner = inner_section_extents(solid, m / 2.0)
        if inner is None:
            problems.append("nut bore is filled or missing")
        else:
            check("simplified_bore_diameter", inner["xlen"], d1, SLICE_TOLERANCE_MM)
            check("simplified_bore_diameter_y", inner["ylen"], d1, SLICE_TOLERANCE_MM)
            check("bore_concentric_x", (inner["xmin"] + inner["xmax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
            check("bore_concentric_y", (inner["ymin"] + inner["ymax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
    else:
        start = metadata["visual_region_start_mm"]; end = metadata["visual_region_end_mm"]
        step = metadata["pitch_mm"] / 20.0
        diameters = []
        z = start + step
        while z < end - step:
            section = inner_section_extents(solid, z)
            if section is not None:
                diameters.append(section["xlen"])
            z += step
        if not diameters:
            problems.append("visual internal thread has no measurable bore")
        else:
            check("visual_bore_max", max(diameters), metadata["visual_bore_max_diameter_mm"], SLICE_TOLERANCE_MM)
            check("visual_bore_min", min(diameters), metadata["visual_bore_min_diameter_mm"], SLICE_TOLERANCE_MM)
        for z in (start + step, end - step, m / 2.0):
            section = inner_section_extents(solid, z)
            if section is None:
                problems.append("visual internal bore is obstructed")
                continue
            check("visual_bore_concentric_x", (section["xmin"] + section["xmax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
            check("visual_bore_concentric_y", (section["ymin"] + section["ymax"]) / 2.0, 0.0, SLICE_TOLERANCE_MM)
        # Independent feature checks at the declared phase positions verify the
        # pitch, crest/root alternation and flat widths from the actual solid.
        visual_pitch = metadata["visual_groove_pitch_mm"]
        root_width = visual_pitch / 8.0
        crest_width = visual_pitch / 4.0
        flank_width = 5.0 * visual_pitch / 16.0
        for index in range(min(metadata["visual_groove_count"], 3)):
            base = start + index * visual_pitch
            crest = inner_section_extents(solid, base + crest_width / 2.0)
            root = inner_section_extents(solid, base + crest_width + flank_width + root_width / 2.0)
            if root is None or crest is None:
                problems.append("visual internal profile is missing a root or crest flat")
                break
            check("visual_root_flat", root["xlen"], metadata["visual_bore_max_diameter_mm"], 0.01)
            check("visual_crest_flat", crest["xlen"], metadata["visual_bore_min_diameter_mm"], 0.01)

    # An entrance cone must meet the straight bore without a circular shoulder.
    if metadata.get("bore_upper_entrance_diameter_mm") is not None:
        depth = metadata["bore_upper_entrance_depth_mm"]
        below = inner_section_extents(solid, m - depth - 0.01)
        if below is None:
            problems.append("no bore below the upper entrance")
        else:
            check("upper_entrance_base_bore", below["xlen"], d1, 0.05)
    if metadata.get("bore_lower_entrance_diameter_mm") is not None:
        depth = metadata["bore_lower_entrance_depth_mm"]
        above = inner_section_extents(solid, depth + 0.01)
        if above is None:
            problems.append("no bore above the lower entrance")
        else:
            check("lower_entrance_base_bore", above["xlen"], d1, 0.05)
    if metadata.get("bore_upper_entrance_diameter_mm") is not None:
        upper = inner_section_extents(solid, m - 0.001)
        if upper is None:
            problems.append("no material at the upper bore entrance")
        else:
            check("upper_bore_entrance", upper["xlen"], metadata["bore_upper_entrance_diameter_mm"], 0.02)
    if metadata.get("bore_lower_entrance_diameter_mm") is not None:
        lower = inner_section_extents(solid, 0.001)
        if lower is None:
            problems.append("no material at the lower bore entrance")
        else:
            check("lower_bore_entrance", lower["xlen"], metadata["bore_lower_entrance_diameter_mm"], 0.02)

    # The bore must be open at both bearing ends, not merely at mid-height.
    for z in (0.001, m / 2.0, m - 0.001):
        if inner_section_extents(solid, z) is None:
            problems.append(f"nut bore is obstructed at z={z:.6g} mm")
    # Open through-bore and a positive wall at the mid-height.
    middle_outer = slice_extents(solid, m / 2.0)
    middle_inner = inner_section_extents(solid, m / 2.0)
    if middle_inner is None:
        problems.append("nut bore is not open at mid-height")
    elif middle_outer is not None:
        if min((middle_outer["xlen"] - middle_inner["xlen"]) / 2.0, (middle_outer["ylen"] - middle_inner["ylen"]) / 2.0) <= MIN_WALL_EPSILON_MM:
            problems.append("nut has no positive remaining wall at mid-height")
    if metadata.get("minimum_remaining_wall_mm") is not None and metadata["minimum_remaining_wall_mm"] <= MIN_WALL_EPSILON_MM:
        problems.append("analytical minimum wall is not positive")

    analytical = metadata.get("analytical_volume_mm3")
    if analytical is not None and abs(measured["volume_mm3"] - analytical) > 1e-8 * analytical:
        problems.append(f"analytical volume mismatch: measured {measured['volume_mm3']:.9g}, expected {analytical:.9g}")

    return {"ok": not problems, "problems": problems, "checks": checks, "measured": measured, "metadata": dict(metadata), "tolerances": {"bounding_mm": BOUNDING_TOLERANCE_MM, "slice_mm": SLICE_TOLERANCE_MM}}


def validate_countersunk_geometry(geometry: Any, resolved: ResolvedFastener) -> dict[str, Any]:
    """Validate a countersunk screw from actual B-rep measurements."""

    meta = geometry.metadata; solid = geometry.solid; measured = measure_shape(solid)
    problems: list[str] = []
    checks: dict[str, Any] = {"single_valid_solid": measured["solid_count"] == 1 and measured["valid"], "positive_volume": measured["volume_mm3"] > 0}
    if not checks["single_valid_solid"]:
        problems.append("expected exactly one valid solid")
    if not checks["positive_volume"]:
        problems.append("solid volume is not positive")
    L = meta["overall_length_mm"]; k = meta["head_height_mm"]; Dk = meta["head_diameter_mm"]; body = meta["body_length_mm"]
    for name, actual, expected in (("zmin", measured["bbox_mm"]["zmin"], -L), ("zmax", measured["bbox_mm"]["zmax"], 0.0), ("head_diameter_y", measured["size_mm"][1], Dk)):
        if abs(actual - expected) > BOUNDING_TOLERANCE_MM:
            problems.append(f"{name}: measured {actual:.9g}, expected {expected:.9g}")
    if meta["drive_form"] == "slotted":
        if measured["size_mm"][0] > Dk + BOUNDING_TOLERANCE_MM:
            problems.append("slotted recess exceeds the head diameter")
    elif abs(measured["size_mm"][0] - Dk) > BOUNDING_TOLERANCE_MM:
        problems.append("head diameter X measurement is incorrect")
    # Actual conical head surface: locate the cone in the head axial range.
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType
    head_cones = []
    for face in solid.Faces():
        box = face.BoundingBox()
        if box.zmax > -meta["rim_height_mm"] + 1e-4 or box.zmin < -k - 1e-4:
            continue
        ad = BRepAdaptor_Surface(face.wrapped)
        if ad.GetType() == GeomAbs_SurfaceType.GeomAbs_Cone:
            head_cones.append(abs(math.degrees(ad.Cone().SemiAngle())))
    if not head_cones:
        problems.append("countersink conical face was not found")
    else:
        angle = 2.0 * max(head_cones)
        if abs(angle - (180.0 - meta["countersink_angle_deg"])) > 0.5:
            problems.append(f"countersink cone angle: measured {angle:.3f}, expected {180.0 - meta['countersink_angle_deg']:.3f}")
    depth = meta.get("drive_recess_depth_mm")
    if depth is None:
        problems.append("drive recess depth metadata is missing")
    else:
        if meta.get("drive_form") == "slotted":
            # A full-width slot intentionally opens through the head sides, so
            # there is no closed inner wire at mid-depth. Probe material instead.
            middle_point = cq.Vector(0.0, 0.0, -depth / 2.0)
            below_point = cq.Vector(0.0, 0.0, -depth - 0.01)
            if solid.isInside(middle_point):
                problems.append("slotted drive recess is missing at mid-depth")
            if not solid.isInside(below_point):
                problems.append("slotted drive recess extends below its declared depth")
        else:
            mid = inner_section_extents(solid, -depth / 2.0)
            if mid is None:
                problems.append("drive recess is missing or obstructed")
            else:
                below = inner_section_extents(solid, -depth - 0.01)
                if below is not None:
                    problems.append("drive recess extends below its declared depth")
    return {"ok": not problems, "problems": problems, "checks": checks, "measured": measured, "metadata": dict(meta)}

def validate_set_screw_geometry(geometry: Any, resolved: ResolvedFastener) -> dict[str, Any]:
    """Validate a set screw from actual B-rep and topology measurements."""
    meta=geometry.metadata; solid=geometry.solid; measured=measure_shape(solid); problems=[]
    if measured["solid_count"]!=1: problems.append("expected exactly one solid")
    if measured["volume_mm3"]<=0: problems.append("volume is not positive")
    if len(solid.Shells())!=1: problems.append("expected exactly one shell")
    L=meta["overall_length_mm"]
    if abs(measured["bbox_mm"]["zmax"])>BOUNDING_TOLERANCE_MM: problems.append("drive entrance plane is not at Z=0")
    if abs(measured["bbox_mm"]["zmin"]+L)>BOUNDING_TOLERANCE_MM: problems.append("tip is not at Z=-L")
    if meta.get("drive_form") == "slotted":
        depth=meta["slot_depth_mm"]
        if solid.isInside(__import__("cadquery").Vector(0,0,-depth/2.0)): problems.append("slotted drive is missing at mid-depth")
        if not solid.isInside(__import__("cadquery").Vector(0,0,-depth-0.01)): problems.append("slotted drive extends below its declared depth")
    else:
        socket=inner_section_extents(solid,-meta["socket_depth_mm"]/2.0)
        if socket is None: problems.append("socket cavity is missing")
        else:
            if abs(socket["xlen"]-meta["socket_across_flats_mm"])>0.01: problems.append("socket across-flats is incorrect")
            if abs(socket["ylen"]-meta["socket_corner_diameter_mm"])>0.01: problems.append("socket across-corners is incorrect")
    if meta["thread_representation"]=="visual":
        if meta.get("visual_groove_count",0)<1: problems.append("visual thread has no grooves")
    if meta["point"]=="dog":
        section=slice_extents(solid,-L+meta["point_axial_extent_mm"]/2.0)
        if section is None: problems.append("dog point section is missing")
    return {"ok":not problems,"problems":problems,"measured":measured,"metadata":dict(meta)}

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
    "inner_section_extents",
    "slice_extents",
    "validate_external_body",
    "validate_socket_head_geometry",
    "validate_countersunk_geometry",
    "validate_set_screw_geometry",
    "validate_hex_nut_geometry",
    "validate_washer_geometry",
    "validate_hex_head_geometry",
    "validate_step_round_trip",
]
