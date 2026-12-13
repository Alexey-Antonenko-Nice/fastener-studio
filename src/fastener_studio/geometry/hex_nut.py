"""Independent parametric hexagonal nut generator.

Supports normal and thin hexagonal nuts with simplified or visual non-helical
internal threads. No ISO/DIN conformity or manufacturing claim is made.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

import cadquery as cq

from ..domain.classification import ComponentCategory, NutGeometry, ThreadDirection
from ..domain.metric_thread import internal_basic_profile, metric_thread_dimensions
from ..domain.resolved import ResolvedFastener
from .errors import (
    CadKernelFailure,
    InconsistentGeometryDimension,
    InvalidGeometry,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
)
from .external_body import UNION_OVERLAP_MM, revolve_points
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres
from .visual_thread import MAX_VISUAL_GROOVES, VisualGroovePlan, plan_visual_grooves

HEX_VERTEX_START_DEG = 30.0
GEOMETRY_CHECK_TOLERANCE_MM = 1e-6
MIN_WALL_EPSILON_MM = 1e-6
COORDINATE_SYSTEM = {
    "axis": "Z", "origin": "centre_of_lower_bearing_plane",
    "lower_bearing_plane": "Z=0", "upper_bearing_plane": "Z=nut_height",
    "direction": "+Z", "units": "mm",
}


@dataclass(frozen=True, slots=True)
class HexNutGeometry:
    solid: Any
    metadata: Mapping[str, Any]


def _length(resolved: ResolvedFastener, key: str, *, required: bool = True) -> float | None:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_um is None:
        if required:
            raise MissingGeometryDimension(f"Resolved nut does not provide {key!r}.", field=key, dataset_id=resolved.standard.dataset_id, details={"missing": [key]})
        return None
    if dimension.kind != "length":
        raise InconsistentGeometryDimension(f"Dimension {key!r} is not a length.", field=key, dataset_id=resolved.standard.dataset_id)
    return micrometres_to_millimetres(dimension.value_um)


def _angle(resolved: ResolvedFastener, key: str, *, required: bool = True) -> float | None:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_mdeg is None:
        if required:
            raise MissingGeometryDimension(
                f"Resolved nut does not provide {key!r}.", field=key,
                dataset_id=resolved.standard.dataset_id, details={"missing": [key]},
            )
        return None
    if dimension.kind != "angle":
        raise InconsistentGeometryDimension(
            f"Dimension {key!r} is not an angle.", field=key,
            dataset_id=resolved.standard.dataset_id,
        )
    return dimension.value_mdeg / 1000.0


def _pair(resolved: ResolvedFastener, first: str, second: str) -> tuple[float | None, float | None]:
    a = _length(resolved, first, required=False)
    b = _length(resolved, second, required=False)
    if (a is None) != (b is None):
        raise InconsistentGeometryDimension(f"{first} and {second} must be declared together.", field=first, dataset_id=resolved.standard.dataset_id)
    return a, b


def _hex_points(across_flats_mm: float) -> list[tuple[float, float]]:
    radius = across_flats_mm / math.sqrt(3.0)
    return [(radius * math.cos(math.radians(HEX_VERTEX_START_DEG + 60 * i)), radius * math.sin(math.radians(HEX_VERTEX_START_DEG + 60 * i))) for i in range(6)]


def _require_supported(resolved: ResolvedFastener, options: GeometryOptions) -> None:
    if resolved.category is not ComponentCategory.NUT:
        raise UnsupportedComponentGeometry("This generator supports nuts only.", field="category", dataset_id=resolved.standard.dataset_id)
    if resolved.variant.nut_geometry not in {
        NutGeometry.HEX.value,
        NutGeometry.THIN_HEX.value,
        NutGeometry.FLANGED.value,
    }:
        raise UnsupportedComponentGeometry(
            "Only normal, thin and flanged hexagonal nuts are supported.",
            field="variant.geometry",
            dataset_id=resolved.standard.dataset_id,
            details={"geometry": resolved.variant.nut_geometry},
        )
    if resolved.thread is None or resolved.thread.direction != ThreadDirection.RIGHT.value:
        raise UnsupportedComponentGeometry("A resolved right-hand internal thread is required.", field="thread.direction", dataset_id=resolved.standard.dataset_id)
    if options.thread_representation not in {ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL}:
        raise UnsupportedComponentGeometry("Only simplified and visual internal thread representations are implemented.", field="thread_representation", dataset_id=resolved.standard.dataset_id)


def _external_envelope(across_flats_mm: float, height_mm: float, lower_r: float | None, lower_z: float | None, upper_r: float | None, upper_z: float | None) -> cq.Workplane:
    corner = across_flats_mm / math.sqrt(3.0)
    points: list[tuple[float, float]] = [(0.0, 0.0), (corner, 0.0)]
    if lower_r is not None and lower_z is not None:
        points = [(0.0, 0.0), (corner - lower_r, 0.0), (corner, lower_z)]
    if upper_r is not None and upper_z is not None:
        points.extend([(corner, height_mm - upper_z), (corner - upper_r, height_mm)])
    else:
        points.append((corner, height_mm))
    points.append((0.0, height_mm))
    deduped: list[tuple[float, float]] = []
    for point in points:
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    return revolve_points(deduped)


def _bore_profile(diameter_mm: float, minor_mm: float, pitch_mm: float, height_mm: float, start_mm: float, end_mm: float, plan: VisualGroovePlan | None) -> list[tuple[float, float]]:
    """Revolved bore cutter profile.

    Simplified: cylindrical basic-minor bore. Visual: a non-helical periodic
    profile starting and ending on the internal crest (basic minor diameter), so
    the unthreaded/tail regions join the cut bore without a radial step.
    """
    if plan is None:
        r = minor_mm / 2.0
        return [(0.0, -UNION_OVERLAP_MM), (r, -UNION_OVERLAP_MM), (r, height_mm + UNION_OVERLAP_MM), (0.0, height_mm + UNION_OVERLAP_MM)]
    profile = internal_basic_profile(diameter_mm, pitch_mm)
    r_crest = profile.crest_diameter_mm / 2.0
    r_root = profile.root_diameter_mm / 2.0
    crest = profile.crest_width_mm
    root = profile.root_width_mm
    flank = profile.flank_axial_mm
    points = [(0.0, -UNION_OVERLAP_MM), (r_crest, -UNION_OVERLAP_MM), (r_crest, start_mm)]
    base = start_mm
    for _ in range(plan.groove_count):
        points.append((r_crest, base + crest))
        points.append((r_root, base + crest + flank))
        points.append((r_root, base + crest + flank + root))
        points.append((r_crest, base + pitch_mm))
        base += pitch_mm
    if plan.tail_length_mm > 0:
        points.append((r_crest, end_mm))
    points.extend([(r_crest, height_mm + UNION_OVERLAP_MM), (0.0, height_mm + UNION_OVERLAP_MM)])
    return points


def _external_radius(z: float, s: float, h: float, lr: float | None, lz: float | None, ur: float | None, uz: float | None) -> float:
    corner = s / math.sqrt(3.0)
    if lr is not None and lz is not None and z < lz:
        return corner - lr * (1.0 - z / lz)
    if ur is not None and uz is not None and z > h - uz:
        return corner - ur * ((z - (h - uz)) / uz)
    return corner


def _minimum_wall(s: float, h: float, d: float, d1: float, plan: VisualGroovePlan | None, start: float, end: float, lr: float | None, lz: float | None, ur: float | None, uz: float | None, uopen: float | None, udepth: float | None, lopen: float | None, ldepth: float | None) -> float:
    bounds = {0.0, h}
    for v in (lz, h - uz if uz else None, start, end, udepth, h - ldepth if ldepth else None):
        if v is not None and 0 < v < h:
            bounds.add(v)
    zs = sorted(bounds)
    zs += [(a + b) / 2 for a, b in zip(zs, zs[1:])]
    minimum = float("inf")
    for z in zs:
        if z < 0 or z > h:
            continue
        max_r = (d / 2.0) if plan is not None else (d1 / 2.0)
        if uopen is not None and udepth is not None and z > h - udepth:
            max_r = max(max_r, uopen / 2.0)
        if lopen is not None and ldepth is not None and z < ldepth:
            max_r = max(max_r, lopen / 2.0)
        minimum = min(minimum, _external_radius(z, s, h, lr, lz, ur, uz) - max_r)
    return minimum


def _analytical(visual: bool, s: float, h: float, d: float, d1: float, plan: VisualGroovePlan | None, start: float, end: float, pitch: float, chamfered: bool) -> float | None:
    if chamfered:
        return None
    blank = h * math.sqrt(3.0) * s * s / 2.0
    if not visual:
        return blank - h * math.pi * d1 * d1 / 4.0
    assert plan is not None
    points = _bore_profile(d, d1, pitch, h, start, end, plan)
    bore = 0.0
    for (r1, z1), (r2, z2) in zip(points, points[1:]):
        if z2 <= z1:
            continue
        # The cutter deliberately extends past both bearing planes to guarantee
        # an open bore. Clip the exact frustum integration to the nut height;
        # those extensions are not part of the nut.
        za = max(z1, 0.0)
        zb = min(z2, h)
        if zb <= za:
            continue
        ta = (za - z1) / (z2 - z1)
        tb = (zb - z1) / (z2 - z1)
        ra = r1 + (r2 - r1) * ta
        rb = r1 + (r2 - r1) * tb
        bore += math.pi * (zb - za) * (ra * ra + ra * rb + rb * rb) / 3.0
    return blank - bore


def build_hex_nut(resolved: ResolvedFastener, options: GeometryOptions | None = None) -> HexNutGeometry:
    options = options or GeometryOptions()
    _require_supported(resolved, options)
    assert resolved.thread is not None
    d = micrometres_to_millimetres(resolved.thread.diameter_um)
    p = micrometres_to_millimetres(resolved.thread.pitch_um)
    h_basic = math.sqrt(3.0) * p / 2.0
    d1 = d - 5.0 * h_basic / 4.0
    metric = metric_thread_dimensions(d, p)
    s = _length(resolved, "width_across_flats")
    m = _length(resolved, "nut_height")
    assert s is not None and m is not None
    flanged = resolved.variant.nut_geometry == NutGeometry.FLANGED.value
    flange_diameter = _length(resolved, "flange_diameter") if flanged else None
    flange_thickness = _length(resolved, "flange_thickness") if flanged else None
    flange_angle = _angle(resolved, "flange_upper_angle_deg") if flanged else None
    if flanged:
        assert flange_diameter is not None and flange_thickness is not None and flange_angle is not None
        if flange_diameter <= 2.0 * s / math.sqrt(3.0):
            raise InconsistentGeometryDimension(
                "The flange must enclose the ideal hexagon corners.",
                field="flange_diameter", dataset_id=resolved.standard.dataset_id,
            )
        if not (0 < flange_thickness < m):
            raise InconsistentGeometryDimension(
                "Flange thickness must be positive and smaller than nut height.",
                field="flange_thickness", dataset_id=resolved.standard.dataset_id,
            )
        if not (0.0 <= flange_angle <= 80.0):
            raise InconsistentGeometryDimension(
                "Flange upper angle must be between 0 and 80 degrees.",
                field="flange_upper_angle_deg", dataset_id=resolved.standard.dataset_id,
            )
    if min(d, d1, p, s, m) <= 0 or d >= s:
        raise InconsistentGeometryDimension("Nut dimensions must be positive and the bore must fit inside the nominal flats.", field="width_across_flats", dataset_id=resolved.standard.dataset_id)
    lr, lz = _pair(resolved, "nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial")
    ur, uz = _pair(resolved, "nut_top_chamfer_radial", "nut_top_chamfer_axial")
    if flanged and (lr is not None or lz is not None):
        raise InconsistentGeometryDimension(
            "A flanged nut does not use the ordinary nut lower external chamfer.",
            field="nut_bottom_chamfer_axial", dataset_id=resolved.standard.dataset_id,
        )
    for label, radial, axial in (("nut_top_chamfer", ur, uz), ("nut_bottom_chamfer", lr, lz)):
        if radial is not None and axial is not None:
            if radial <= 0 or axial <= 0 or axial >= m or s / math.sqrt(3.0) - radial < s / 2.0:
                raise InconsistentGeometryDimension(f"{label} has invalid extents.", field=f"{label}_axial", dataset_id=resolved.standard.dataset_id)
    if uz is not None and lz is not None and uz + lz >= m:
        raise InconsistentGeometryDimension("Upper and lower external chamfers overlap.", field="nut_top_chamfer_axial", dataset_id=resolved.standard.dataset_id)
    lopen, ldepth = _pair(resolved, "bore_lower_entrance_diameter", "bore_lower_entrance_depth")
    uopen, udepth = _pair(resolved, "bore_upper_entrance_diameter", "bore_upper_entrance_depth")
    for label, opening, depth in (("bore_upper_entrance", uopen, udepth), ("bore_lower_entrance", lopen, ldepth)):
        if opening is not None and depth is not None:
            if opening <= d1 or depth <= 0 or depth >= m or opening / 2.0 >= s / 2.0:
                raise InconsistentGeometryDimension(f"{label} has invalid opening/depth.", field=f"{label}_diameter", dataset_id=resolved.standard.dataset_id)
    if udepth is not None and ldepth is not None and udepth + ldepth >= m:
        raise InconsistentGeometryDimension("Upper and lower bore entrances overlap.", field="bore_upper_entrance_depth", dataset_id=resolved.standard.dataset_id)
    flange_cone_apex = (
        flange_thickness + (flange_diameter / 2.0) * math.tan(math.radians(flange_angle))
        if flanged
        else None
    )
    flange_cone_flat = (
        flange_thickness + (flange_diameter / 2.0 - s / 2.0) * math.tan(math.radians(flange_angle))
        if flanged
        else None
    )
    flange_cone_corner = (
        flange_thickness
        + (flange_diameter / 2.0 - s / math.sqrt(3.0)) * math.tan(math.radians(flange_angle))
        if flanged
        else None
    )
    if flanged:
        assert flange_cone_apex is not None and flange_cone_flat is not None and flange_cone_corner is not None
        top_limit = m - (uz or 0.0)
        if flange_cone_apex > m or flange_cone_flat >= top_limit or flange_cone_corner >= top_limit:
            raise InconsistentGeometryDimension(
                "The conical flange leaves insufficient usable wrenching height or intersects the top chamfer.",
                field="flange_upper_angle_deg", dataset_id=resolved.standard.dataset_id,
            )

    start = ldepth or 0.0
    end = m - (udepth or 0.0)
    plan = plan_visual_grooves(d, p, start, end) if options.thread_representation is ThreadRepresentation.VISUAL else None
    minimum_wall = _minimum_wall(s, m, d, d1, plan, start, end, lr, lz, ur, uz, uopen, udepth, lopen, ldepth)
    if minimum_wall <= MIN_WALL_EPSILON_MM:
        raise InconsistentGeometryDimension("The nut has no positive remaining radial wall.", field="width_across_flats", dataset_id=resolved.standard.dataset_id)
    try:
        prism = cq.Workplane("XY").polyline(_hex_points(s)).close().extrude(m).val()
        blank = prism.intersect(
            _external_envelope(s, m, None if flanged else lr, None if flanged else lz, ur, uz).val()
        )
        if flanged:
            assert flange_diameter is not None and flange_thickness is not None and flange_angle is not None
            if flange_angle == 0:
                points = [(0.0, 0.0), (flange_diameter / 2.0, 0.0), (flange_diameter / 2.0, flange_thickness), (0.0, flange_thickness)]
            else:
                assert flange_cone_apex is not None
                points = [(0.0, 0.0), (flange_diameter / 2.0, 0.0), (flange_diameter / 2.0, flange_thickness), (0.0, flange_cone_apex)]
            blank = cq.Workplane("XY").add(blank).union(revolve_points(points)).val()
        bore = revolve_points(_bore_profile(d, d1, p, m, start, end, plan)).val()
        shape = blank.cut(bore)
        if lopen is not None and ldepth is not None:
            shape = shape.cut(cq.Solid.makeCone(lopen / 2.0, d1 / 2.0, ldepth, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1)))
        if uopen is not None and udepth is not None:
            shape = shape.cut(cq.Solid.makeCone(d1 / 2.0, uopen / 2.0, udepth, cq.Vector(0, 0, m - udepth), cq.Vector(0, 0, 1)))
    except Exception as exc:  # noqa: BLE001
        raise CadKernelFailure("The CAD kernel failed while constructing the hexagonal nut.", dataset_id=resolved.standard.dataset_id, details={"reason": exc.__class__.__name__}) from exc
    if not shape.isValid() or len(shape.Solids()) != 1 or shape.Volume() <= 0:
        raise InvalidGeometry("The nut generator did not produce exactly one valid solid with positive volume.", dataset_id=resolved.standard.dataset_id, details={"solid_count": len(shape.Solids()), "valid": bool(shape.isValid())})
    box = shape.BoundingBox()
    head_x = flange_diameter if flanged else s
    head_y = flange_diameter if flanged else 2 * s / math.sqrt(3.0)
    for name, actual, expected in (("zmin", box.zmin, 0.0), ("zmax", box.zmax, m), ("xlen", box.xlen, head_x), ("ylen", box.ylen, head_y)):
        if abs(actual - expected) > GEOMETRY_CHECK_TOLERANCE_MM:
            raise InvalidGeometry(f"Generated nut bounding box check {name!r} failed.", dataset_id=resolved.standard.dataset_id, details={"actual": actual, "expected": expected})
    analytical = None if flanged else _analytical(plan is not None, s, m, d, d1, plan, start, end, p, any(v is not None for v in (lr, ur, lopen, uopen)))
    visual_depth = (d - d1) / 2.0
    metadata = {
        "generator": "hex_nut", "units": "mm", "coordinate_system": dict(COORDINATE_SYSTEM), "hex_orientation_deg": HEX_VERTEX_START_DEG,
        "nut_form": (
            "flanged" if flanged
            else "thin" if resolved.variant.nut_geometry == NutGeometry.THIN_HEX.value
            else "normal"
        ),
        "nut_height_mm": m, "width_across_flats_mm": s, "ideal_corner_diameter_mm": 2 * s / math.sqrt(3.0),
        "flange_diameter_mm": flange_diameter,
        "flange_thickness_mm": flange_thickness,
        "flange_upper_angle_deg": flange_angle,
        "flange_cone_apex_z_mm": flange_cone_apex,
        "flange_cone_flat_intersection_z_mm": flange_cone_flat,
        "flange_cone_corner_intersection_z_mm": flange_cone_corner,
        "effective_wrenching_height_mm": (
            m - flange_cone_flat - (uz or 0.0) if flanged and flange_cone_flat is not None else None
        ),
        "ideal_corner_diameter_basis": "regular_hexagon_from_width_across_flats", "nominal_major_diameter_mm": d, "basic_pitch_diameter_mm": metric.basic_pitch_diameter_mm, "basic_internal_minor_diameter_mm": d1, "external_design_minor_diameter_mm": metric.external_design_minor_diameter_mm, "pitch_mm": p,
        "thread_representation": options.thread_representation.value, "requested_thread_representation": options.thread_representation.value,
        "actual_thread_representation": options.thread_representation.value,
        "thread_envelope": "internal_basic_minor_diameter_bore" if plan is None else "internal_visual_annular_grooves", "non_helical": True, "functional_thread": False,
        "simplified_bore_diameter_mm": d1 if plan is None else None,
        "simplified_bore_policy": "basic_internal_minor_diameter",
        "visual_bore_max_diameter_mm": d if plan is not None else None,
        "visual_bore_min_diameter_mm": d1 if plan is not None else None,
        "visual_internal_crest_diameter_mm": d1 if plan is not None else None,
        "visual_internal_root_diameter_mm": d if plan is not None else None,
        "visual_radial_depth_mm": visual_depth if plan is not None else None,
        "visual_crest_width_mm": p / 4.0 if plan is not None else None,
        "visual_root_width_mm": p / 8.0 if plan is not None else None,
        "visual_flank_axial_mm": 5.0 * p / 16.0 if plan is not None else None,
        "visual_included_flank_angle_deg": 60.0 if plan is not None else None,
        "visual_region_start_mm": start if plan is not None else None, "visual_region_end_mm": end if plan is not None else None,
        "visual_groove_count": plan.groove_count if plan is not None else None, "visual_groove_pitch_mm": p if plan is not None else None,
        "visual_phase_policy": "crest_flat_at_visual_region_start" if plan is not None else None,
        "visual_tail_policy": "minor_diameter_cylindrical_tail_after_complete_periods" if plan is not None else None,
        "visual_tail_length_mm": plan.tail_length_mm if plan is not None else None, "visual_tail_adjusted": plan.tail_adjusted if plan is not None else None,
        "visual_max_grooves": MAX_VISUAL_GROOVES if plan is not None else None, "visual_profile_policy": "truncated_60_degree_annular_internal_profile" if plan is not None else None,
        "nut_top_chamfer_radial_mm": ur, "nut_top_chamfer_axial_mm": uz, "nut_bottom_chamfer_radial_mm": lr, "nut_bottom_chamfer_axial_mm": lz,
        "bore_upper_entrance_diameter_mm": uopen, "bore_upper_entrance_depth_mm": udepth, "bore_lower_entrance_diameter_mm": lopen, "bore_lower_entrance_depth_mm": ldepth,
        "minimum_remaining_wall_mm": minimum_wall, "analytical_volume_mm3": analytical,
        "production_supported": resolved.production_supported, "dataset_id": resolved.standard.dataset_id, "standard_designation": resolved.standard.designation, "standard_edition": resolved.standard.edition,
        "dataset_revision": resolved.standard.dataset_revision, "standard_schema_version": resolved.standard.schema_version,
        "notes": [
            "No ISO/DIN conformity or manufacturing claim.",
            "Visual internal threads are non-helical annular grooves and are not functional.",
            "The simplified bore is the basic internal minor diameter, not a tolerance-class fit.",
        ],
    }
    return HexNutGeometry(solid=shape, metadata=metadata)


__all__ = ["COORDINATE_SYSTEM", "HEX_VERTEX_START_DEG", "HexNutGeometry", "build_hex_nut"]
