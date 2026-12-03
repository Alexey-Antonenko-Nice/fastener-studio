"""Independent cylindrical socket-head cap screw generator.

This module consumes a typed ``ResolvedFastener`` and reuses
``geometry.external_body`` for the lower body and external thread. The head is a
revolved cylindrical profile with an optional top/lower chamfer, and an internal
regular-hexagonal socket is cut from the head. The socket bottom is planar.

The geometry is synthetic-development-only: no ISO 4762 or DIN 912 dimensional
data is embedded and no manufacturing conformity is claimed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

import cadquery as cq

from ..domain.classification import (
    ComponentCategory,
    DriveType,
    HeadGeometry,
    LengthReference,
    ThreadCoverage,
    ThreadDirection,
)
from ..domain.metric_thread import metric_thread_dimensions
from ..domain.resolved import ResolvedFastener
from .errors import (
    CadKernelFailure,
    InconsistentGeometryDimension,
    InvalidGeometry,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
)
from .external_body import UNION_OVERLAP_MM, build_external_body, revolve_points
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres, millidegrees_to_degrees
from .visual_thread import MAX_VISUAL_GROOVES, VisualGroovePlan, plan_visual_grooves

SOCKET_VERTEX_START_DEG = 30.0
MIN_HEAD_CHAMFER_EXTENT_MM = 0.0
MIN_WALL_EPSILON_MM = 1e-6
#: The entrance cone terminates just inside the socket inscribed radius, never at
#: the circumscribed (corner) radius; this prevents a circular shoulder at the
#: bottom of the entrance chamfer. The inset is a construction safeguard, not an
#: external dimensional tolerance.
SOCKET_ENTRANCE_CONE_INSET_MM = 1e-3
GEOMETRY_CHECK_TOLERANCE_MM = 1e-6

COORDINATE_SYSTEM = {
    "axis": "Z",
    "origin": "centre_of_bearing_face",
    "bearing_plane": "Z=0",
    "head_direction": "+Z",
    "body_direction": "-Z",
    "units": "mm",
}


@dataclass(frozen=True, slots=True)
class SocketHeadGeometry:
    solid: Any
    metadata: Mapping[str, Any]


def _length(resolved: ResolvedFastener, key: str, *, required: bool = True) -> float | None:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_um is None:
        if required:
            raise MissingGeometryDimension(
                f"Resolved fastener does not provide the dimension {key!r}.",
                field=key,
                dataset_id=resolved.standard.dataset_id,
                details={"missing": [key]},
            )
        return None
    if dimension.kind != "length":
        raise InconsistentGeometryDimension(
            f"Dimension {key!r} is not a length.",
            field=key,
            dataset_id=resolved.standard.dataset_id,
        )
    return micrometres_to_millimetres(dimension.value_um)


def _angle(resolved: ResolvedFastener, key: str) -> float | None:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_mdeg is None:
        return None
    if dimension.kind != "angle":
        raise InconsistentGeometryDimension(
            f"Dimension {key!r} is not an angle.",
            field=key,
            dataset_id=resolved.standard.dataset_id,
        )
    return millidegrees_to_degrees(dimension.value_mdeg)


def _inconsistent(resolved: ResolvedFastener, message: str, field: str) -> InconsistentGeometryDimension:
    return InconsistentGeometryDimension(
        message, field=field, dataset_id=resolved.standard.dataset_id
    )


def _hex_points(across_flats_mm: float) -> list[tuple[float, float]]:
    radius = across_flats_mm / math.sqrt(3.0)
    return [
        (
            radius * math.cos(math.radians(SOCKET_VERTEX_START_DEG + 60.0 * index)),
            radius * math.sin(math.radians(SOCKET_VERTEX_START_DEG + 60.0 * index)),
        )
        for index in range(6)
    ]


def _require_supported(resolved: ResolvedFastener, options: GeometryOptions) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "This generator supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head != HeadGeometry.CYLINDRICAL.value:
        raise UnsupportedComponentGeometry(
            "This generator supports the plain cylindrical head only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
            details={"head": resolved.variant.head},
        )
    if resolved.variant.drive != DriveType.INTERNAL_HEX.value:
        raise UnsupportedComponentGeometry(
            "This generator supports the internal hexagonal socket only.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
            details={"drive": resolved.variant.drive},
        )
    for key in (
        "width_across_flats",
        "bearing_face_diameter",
        "bearing_face_height",
        "head_chamfer_angle_deg",
        "countersink_angle_deg",
    ):
        dimension = resolved.dimensions.get(key)
        if dimension is not None and (
            getattr(dimension, "value_um", None) is not None
            or getattr(dimension, "value_mdeg", None) is not None
            or dimension.nominal is not None
        ):
            raise UnsupportedComponentGeometry(
                f"The cylindrical socket-head generator does not support the resolved head dimension {key!r}.",
                field=key,
                dataset_id=resolved.standard.dataset_id,
                details={"unsupported_dimension": key},
            )
    if resolved.length is None or resolved.length.reference != LengthReference.FROM_BEARING_FACE.value:
        raise UnsupportedComponentGeometry(
            "This generator requires a resolved length reference 'from_bearing_face'.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.direction != ThreadDirection.RIGHT.value:
        raise UnsupportedComponentGeometry(
            "Only a resolved right-hand external thread is supported.",
            field="thread.direction",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread.coverage not in {ThreadCoverage.FULL.value, ThreadCoverage.PARTIAL.value}:
        raise UnsupportedComponentGeometry(
            "Unsupported thread coverage.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if options.thread_representation not in {
        ThreadRepresentation.SIMPLIFIED,
        ThreadRepresentation.VISUAL,
    }:
        raise UnsupportedComponentGeometry(
            "Only simplified and visual external thread representations are implemented.",
            field="thread_representation",
            dataset_id=resolved.standard.dataset_id,
        )


def _optional_pair(
    resolved: ResolvedFastener, first: str, second: str, *, field: str
) -> tuple[float | None, float | None]:
    a = _length(resolved, first, required=False)
    b = _length(resolved, second, required=False)
    if (a is None) != (b is None):
        raise _inconsistent(
            resolved,
            f"{first} and {second} must be declared together.",
            field=field,
        )
    return a, b


def _outer_radius_at(
    z_mm: float,
    *,
    head_radius_mm: float,
    head_height_mm: float,
    bearing_radius_mm: float,
    lower_axial_mm: float | None,
    top_radial_mm: float | None,
    top_axial_mm: float | None,
) -> float:
    if lower_axial_mm is not None and z_mm < lower_axial_mm:
        return bearing_radius_mm + (head_radius_mm - bearing_radius_mm) * (z_mm / lower_axial_mm)
    if top_axial_mm is not None and z_mm > head_height_mm - top_axial_mm:
        return head_radius_mm - (top_radial_mm or 0.0) * (
            (z_mm - (head_height_mm - top_axial_mm)) / top_axial_mm
        )
    return head_radius_mm


def _minimum_remaining_wall(
    *,
    head_radius_mm: float,
    head_height_mm: float,
    bearing_radius_mm: float,
    socket_corner_radius_mm: float,
    socket_bottom_mm: float,
    entrance_radius_mm: float | None,
    entrance_depth_mm: float | None,
    lower_axial_mm: float | None,
    top_radial_mm: float | None,
    top_axial_mm: float | None,
) -> float:
    boundaries = {socket_bottom_mm, head_height_mm}
    if entrance_depth_mm is not None:
        boundaries.add(head_height_mm - entrance_depth_mm)
    if lower_axial_mm is not None and lower_axial_mm > socket_bottom_mm:
        boundaries.add(lower_axial_mm)
    if top_axial_mm is not None and head_height_mm - top_axial_mm > socket_bottom_mm:
        boundaries.add(head_height_mm - top_axial_mm)
    ordered = sorted(boundaries)
    samples = set(ordered)
    samples.update((a + b) / 2.0 for a, b in zip(ordered, ordered[1:]))
    minimum = float("inf")
    for z_mm in samples:
        if entrance_radius_mm is not None and entrance_depth_mm is not None and z_mm > head_height_mm - entrance_depth_mm:
            cavity = socket_corner_radius_mm + (entrance_radius_mm - socket_corner_radius_mm) * (
                (z_mm - (head_height_mm - entrance_depth_mm)) / entrance_depth_mm
            )
        else:
            cavity = socket_corner_radius_mm
        outer = _outer_radius_at(
            z_mm,
            head_radius_mm=head_radius_mm,
            head_height_mm=head_height_mm,
            bearing_radius_mm=bearing_radius_mm,
            lower_axial_mm=lower_axial_mm,
            top_radial_mm=top_radial_mm,
            top_axial_mm=top_axial_mm,
        )
        minimum = min(minimum, outer - cavity)
    return minimum


def _head_profile(
    *,
    head_radius_mm: float,
    head_height_mm: float,
    bearing_radius_mm: float,
    top_radial_mm: float | None,
    top_axial_mm: float | None,
    lower_radial_mm: float | None,
    lower_axial_mm: float | None,
) -> cq.Workplane:
    points: list[tuple[float, float]] = [(0.0, 0.0), (bearing_radius_mm, 0.0)]
    if lower_radial_mm is not None and lower_axial_mm is not None:
        points.append((head_radius_mm, lower_axial_mm))
    if top_radial_mm is not None and top_axial_mm is not None:
        points.append((head_radius_mm, head_height_mm - top_axial_mm))
        points.append((head_radius_mm - top_radial_mm, head_height_mm))
    else:
        points.append((head_radius_mm, head_height_mm))
    points.append((0.0, head_height_mm))
    deduped: list[tuple[float, float]] = []
    for point in points:
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    return revolve_points(deduped)


def build_socket_head_fastener(
    resolved: ResolvedFastener, options: GeometryOptions | None = None
) -> SocketHeadGeometry:
    options = options or GeometryOptions()
    _require_supported(resolved, options)
    assert resolved.thread is not None and resolved.length is not None

    diameter_mm = micrometres_to_millimetres(resolved.thread.diameter_um)
    pitch_mm = micrometres_to_millimetres(resolved.thread.pitch_um)
    length_mm = micrometres_to_millimetres(resolved.length.nominal_um)
    head_diameter_mm = _length(resolved, "head_diameter")
    head_height_mm = _length(resolved, "head_height")
    socket_waf_mm = _length(resolved, "drive_recess_across_flats")
    socket_depth_mm = _length(resolved, "drive_recess_depth")
    assert head_diameter_mm is not None and head_height_mm is not None
    assert socket_waf_mm is not None and socket_depth_mm is not None
    if min(diameter_mm, pitch_mm, length_mm, head_diameter_mm, head_height_mm, socket_waf_mm, socket_depth_mm) <= 0:
        raise _inconsistent(resolved, "All nominal dimensions must be positive.", "head_diameter")

    partial = resolved.thread.coverage == ThreadCoverage.PARTIAL.value
    if partial:
        if resolved.thread.threaded_length_um is None:
            raise MissingGeometryDimension(
                "Partial thread coverage requires a resolved threaded_length.",
                field="thread.threaded_length",
                dataset_id=resolved.standard.dataset_id,
            )
        threaded_length_mm = micrometres_to_millimetres(resolved.thread.threaded_length_um)
    else:
        threaded_length_mm = length_mm
    if not (0 < threaded_length_mm <= length_mm):
        raise _inconsistent(resolved, "The threaded length must be positive and no longer than the nominal length.", "thread.threaded_length")

    shank_diameter_mm = _length(resolved, "shank_diameter", required=False)
    if partial and shank_diameter_mm is None:
        raise MissingGeometryDimension(
            "Partial thread coverage requires an explicit resolved shank diameter.",
            field="shank_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if shank_diameter_mm is not None and shank_diameter_mm <= 0:
        raise _inconsistent(resolved, "shank_diameter must be positive.", "shank_diameter")

    top_radial, top_axial = _optional_pair(resolved, "head_top_chamfer_radial", "head_top_chamfer_axial", field="head_top_chamfer_radial")
    lower_radial, lower_axial = _optional_pair(resolved, "head_lower_chamfer_radial", "head_lower_chamfer_axial", field="head_lower_chamfer_radial")
    entrance_diameter, entrance_depth = _optional_pair(resolved, "socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth", field="socket_entrance_chamfer_diameter")

    head_radius = head_diameter_mm / 2.0
    if head_diameter_mm <= max(diameter_mm, shank_diameter_mm or 0.0):
        raise _inconsistent(resolved, "The cylindrical head must be larger than the body/shank diameter.", "head_diameter")
    if head_height_mm <= 0:
        raise _inconsistent(resolved, "Head height must be positive.", "head_height")

    for label, radial, axial in (
        ("head_top_chamfer", top_radial, top_axial),
        ("head_lower_chamfer", lower_radial, lower_axial),
    ):
        if radial is not None and axial is not None:
            if radial <= 0 or axial <= 0 or radial >= head_radius:
                raise _inconsistent(resolved, f"{label} must have positive radial/axial extents smaller than the head radius.", f"{label}_radial")
            if axial >= head_height_mm:
                raise _inconsistent(resolved, f"{label} axial extent must be smaller than head height.", f"{label}_axial")
    if top_axial is not None and lower_axial is not None and top_axial + lower_axial >= head_height_mm:
        raise _inconsistent(resolved, "Top and lower head chamfers overlap axially.", "head_top_chamfer_axial")

    bearing_radius = head_radius - (lower_radial or 0.0)
    if bearing_radius <= diameter_mm / 2.0 or (shank_diameter_mm is not None and bearing_radius <= shank_diameter_mm / 2.0):
        raise _inconsistent(resolved, "The bearing-region radius must be larger than the body/shank radius.", "head_lower_chamfer_radial")

    corner_radius = socket_waf_mm / math.sqrt(3.0)
    corner_diameter = 2.0 * corner_radius
    top_face_radius = head_radius - (top_radial or 0.0)
    if corner_radius >= head_radius or corner_radius >= top_face_radius:
        raise _inconsistent(resolved, "The socket corners exceed the cylindrical head envelope or top face.", "drive_recess_across_flats")
    if socket_depth_mm >= head_height_mm:
        raise _inconsistent(resolved, "The socket depth must be smaller than the head height.", "drive_recess_depth")
    socket_bottom = head_height_mm - socket_depth_mm
    if socket_bottom <= 0:
        raise _inconsistent(resolved, "The socket would penetrate the bearing plane.", "drive_recess_depth")
    if lower_axial is not None and socket_bottom <= lower_axial:
        raise _inconsistent(resolved, "The socket bottom must remain above the lower head chamfer.", "drive_recess_depth")

    if entrance_diameter is not None and entrance_depth is not None:
        if entrance_depth <= 0 or entrance_depth >= socket_depth_mm:
            raise _inconsistent(resolved, "The socket entrance chamfer depth must be positive and smaller than the socket depth.", "socket_entrance_chamfer_depth")
        if entrance_diameter <= corner_diameter:
            raise _inconsistent(resolved, "The socket entrance opening must be larger than the socket corner diameter.", "socket_entrance_chamfer_diameter")
        if entrance_diameter >= 2.0 * top_face_radius:
            raise _inconsistent(resolved, "The socket entrance opening would break through the top face rim.", "socket_entrance_chamfer_diameter")

    minimum_wall = _minimum_remaining_wall(
        head_radius_mm=head_radius,
        head_height_mm=head_height_mm,
        bearing_radius_mm=bearing_radius,
        socket_corner_radius_mm=corner_radius,
        socket_bottom_mm=socket_bottom,
        entrance_radius_mm=(entrance_diameter / 2.0 if entrance_diameter is not None else None),
        entrance_depth_mm=entrance_depth,
        lower_axial_mm=lower_axial,
        top_radial_mm=top_radial,
        top_axial_mm=top_axial,
    )
    if minimum_wall <= MIN_WALL_EPSILON_MM:
        raise _inconsistent(
            resolved,
            "The socket/cavity would leave no positive remaining wall at some axial position.",
            "drive_recess_across_flats",
        )

    transition_radius_mm = _length(resolved, "transition_radius", required=False)
    envelope_mm = _length(resolved, "transition_envelope_diameter", required=False)
    transition_outer_mm: float | None = None
    if envelope_mm is not None and transition_radius_mm is None:
        raise _inconsistent(resolved, "A transition envelope requires a transition radius.", "transition_envelope_diameter")
    if transition_radius_mm is not None:
        if transition_radius_mm <= 0 or transition_radius_mm >= length_mm:
            raise _inconsistent(resolved, "The transition radius must be positive and shorter than the nominal length.", "transition_radius")
        top_radius = shank_diameter_mm / 2.0 if partial and shank_diameter_mm is not None else diameter_mm / 2.0
        transition_outer_mm = 2.0 * (top_radius + transition_radius_mm)
        limit = 2.0 * bearing_radius
        if transition_outer_mm > limit:
            raise _inconsistent(resolved, "The under-head transition exceeds the bearing-region envelope.", "transition_radius")
        if envelope_mm is not None:
            base = max(diameter_mm, shank_diameter_mm or diameter_mm)
            if not (base <= envelope_mm <= limit) or transition_outer_mm > envelope_mm:
                raise _inconsistent(resolved, "The transition envelope is inconsistent with the transition or bearing region.", "transition_envelope_diameter")
        if partial and threaded_length_mm > length_mm - transition_radius_mm:
            raise _inconsistent(resolved, "The unthreaded shank is shorter than the under-head transition radius.", "threaded_length")

    end_length_mm = _length(resolved, "end_chamfer_length", required=False)
    end_angle_deg = _angle(resolved, "end_chamfer_angle_deg")
    tip_diameter_mm: float | None = None
    if (end_length_mm is None) != (end_angle_deg is None):
        raise _inconsistent(resolved, "The end chamfer length and angle must be resolved together.", "end_chamfer_length")
    if end_length_mm is not None and end_angle_deg is not None:
        if not (5.0 <= end_angle_deg <= 85.0):
            raise _inconsistent(resolved, "The end chamfer angle must be between 5 and 85 degrees from the axis.", "end_chamfer_angle_deg")
        if not (0 < end_length_mm < length_mm) or end_length_mm >= threaded_length_mm:
            raise _inconsistent(resolved, "The end chamfer must be positive, shorter than the nominal length and inside the threaded region.", "end_chamfer_length")
        tip_radius = diameter_mm / 2.0 - end_length_mm * math.tan(math.radians(end_angle_deg))
        if tip_radius <= 0:
            raise _inconsistent(resolved, "The end chamfer removes the whole body diameter.", "end_chamfer_length")
        tip_diameter_mm = 2.0 * tip_radius

    visual_plan: VisualGroovePlan | None = None
    if options.thread_representation is ThreadRepresentation.VISUAL:
        start = -length_mm + (end_length_mm or 0.0)
        end = -length_mm + threaded_length_mm
        if transition_radius_mm is not None:
            end = min(end, -transition_radius_mm)
        visual_plan = plan_visual_grooves(diameter_mm, pitch_mm, start, end)

    try:
        body = build_external_body(
            diameter_mm=diameter_mm,
            length_mm=length_mm,
            threaded_length_mm=threaded_length_mm,
            shank_diameter_mm=shank_diameter_mm,
            partial=partial,
            transition_radius_mm=transition_radius_mm,
            bearing_face_diameter_mm=None,
            bearing_face_height_mm=None,
            end_chamfer_length_mm=end_length_mm,
            end_chamfer_angle_deg=end_angle_deg,
            radial_envelope_mm=bearing_radius,
            visual_plan=visual_plan,
        ).val()
        head = _head_profile(
            head_radius_mm=head_radius,
            head_height_mm=head_height_mm,
            bearing_radius_mm=bearing_radius,
            top_radial_mm=top_radial,
            top_axial_mm=top_axial,
            lower_radial_mm=lower_radial,
            lower_axial_mm=lower_axial,
        ).val()
        combined = body.fuse(head)
        socket_prism = (
            cq.Workplane("XY")
            .polyline(_hex_points(socket_waf_mm))
            .close()
            .extrude(socket_depth_mm + UNION_OVERLAP_MM)
            .translate((0.0, 0.0, socket_bottom))
            .val()
        )
        combined = combined.cut(socket_prism)
        if entrance_diameter is not None and entrance_depth is not None:
            cone_base_radius = socket_waf_mm / 2.0 - SOCKET_ENTRANCE_CONE_INSET_MM
            cone = cq.Solid.makeCone(
                cone_base_radius,
                entrance_diameter / 2.0,
                entrance_depth,
                cq.Vector(0.0, 0.0, head_height_mm - entrance_depth),
                cq.Vector(0.0, 0.0, 1.0),
            )
            combined = combined.cut(cone)
        shape = combined
    except Exception as exc:  # noqa: BLE001
        raise CadKernelFailure(
            "The CAD kernel failed while constructing the cylindrical socket-head fastener.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = shape.Solids()
    if len(solids) != 1 or not shape.isValid() or shape.Volume() <= 0:
        raise InvalidGeometry(
            "The generator did not produce exactly one valid solid with positive volume.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(shape.isValid()), "volume_mm3": float(shape.Volume())},
        )

    box = shape.BoundingBox()
    for name, actual, expected in (
        ("zmin", box.zmin, -length_mm),
        ("zmax", box.zmax, head_height_mm),
        ("xlen", box.xlen, head_diameter_mm),
        ("ylen", box.ylen, head_diameter_mm),
    ):
        if abs(actual - expected) > GEOMETRY_CHECK_TOLERANCE_MM:
            raise InvalidGeometry(f"Generated bounding box check {name!r} failed.", dataset_id=resolved.standard.dataset_id, details={"actual": actual, "expected": expected})

    metadata = _metadata(
        resolved=resolved,
        options=options,
        diameter_mm=diameter_mm,
        pitch_mm=pitch_mm,
        length_mm=length_mm,
        threaded_length_mm=threaded_length_mm,
        shank_diameter_mm=shank_diameter_mm,
        partial=partial,
        head_diameter_mm=head_diameter_mm,
        head_height_mm=head_height_mm,
        bearing_radius_mm=bearing_radius,
        socket_waf_mm=socket_waf_mm,
        socket_corner_diameter_mm=corner_diameter,
        socket_depth_mm=socket_depth_mm,
        socket_bottom_mm=socket_bottom,
        top_radial=top_radial,
        top_axial=top_axial,
        lower_radial=lower_radial,
        lower_axial=lower_axial,
        entrance_diameter=entrance_diameter,
        entrance_depth=entrance_depth,
        transition_radius_mm=transition_radius_mm,
        transition_outer_mm=transition_outer_mm,
        envelope_mm=envelope_mm,
        end_length_mm=end_length_mm,
        end_angle_deg=end_angle_deg,
        tip_diameter_mm=tip_diameter_mm,
        visual_plan=visual_plan,
        minimum_wall_mm=minimum_wall,
        entrance_cone_base_radius_mm=(
            socket_waf_mm / 2.0 - SOCKET_ENTRANCE_CONE_INSET_MM
            if entrance_diameter is not None and entrance_depth is not None
            else None
        ),
        entrance_cone_angle_deg=(
            math.degrees(
                math.atan2(
                    entrance_diameter / 2.0
                    - (socket_waf_mm / 2.0 - SOCKET_ENTRANCE_CONE_INSET_MM),
                    entrance_depth,
                )
            )
            if entrance_diameter is not None and entrance_depth is not None
            else None
        ),
    )
    return SocketHeadGeometry(solid=shape, metadata=metadata)


def _metadata(**kwargs: Any) -> dict[str, Any]:
    resolved = kwargs["resolved"]
    options = kwargs["options"]
    visual_plan = kwargs["visual_plan"]
    return {
        "generator": "socket_head_fastener",
        "units": "mm",
        "coordinate_system": dict(COORDINATE_SYSTEM),
        "socket_orientation_deg": SOCKET_VERTEX_START_DEG,
        "socket_bottom_policy": "planar_synthetic_approximation",
        "thread_representation": options.thread_representation.value,
        "requested_thread_representation": options.thread_representation.value,
        "actual_thread_representation": options.thread_representation.value,
        "thread_envelope": "nominal_major_diameter" if visual_plan is None else "nominal_major_diameter_with_annular_visual_grooves",
        "non_helical": True,
        "functional_thread": False,
        "visual_profile_policy": None if visual_plan is None else "truncated_60_degree_annular_grooves_visual_convention",
        "visual_runout_policy": None if visual_plan is None else "not_applied_non_functional_visual_profile",
        "thread_coverage": resolved.thread.coverage,
        "threaded_length_mm": kwargs["threaded_length_mm"],
        "threaded_region_length_mm": kwargs["threaded_length_mm"],
        "fully_formed_thread_length_mm": None,
        "incomplete_thread_length_mm": None,
        "thread_runout_mm": (
            micrometres_to_millimetres(resolved.dimensions["thread_runout"].value_um)
            if resolved.dimensions.get("thread_runout") is not None and resolved.dimensions["thread_runout"].value_um is not None
            else None
        ),
        "unthreaded_length_mm": max(0.0, kwargs["length_mm"] - kwargs["threaded_length_mm"]),
        "unthreaded_diameter_mm": kwargs["shank_diameter_mm"] if kwargs["partial"] else None,
        "nominal_major_diameter_mm": kwargs["diameter_mm"],
        "pitch_mm": kwargs["pitch_mm"],
        "length_mm": kwargs["length_mm"],
        "head_diameter_mm": kwargs["head_diameter_mm"],
        "head_height_mm": kwargs["head_height_mm"],
        "bearing_region_radius_mm": kwargs["bearing_radius_mm"],
        "socket_width_across_flats_mm": kwargs["socket_waf_mm"],
        "socket_width_across_corners_mm": kwargs["socket_corner_diameter_mm"],
        "socket_depth_mm": kwargs["socket_depth_mm"],
        "socket_bottom_z_mm": kwargs["socket_bottom_mm"],
        "socket_remaining_wall_mm": kwargs["head_diameter_mm"] / 2.0 - kwargs["socket_corner_diameter_mm"] / 2.0,
        "minimum_remaining_wall_mm": kwargs["minimum_wall_mm"],
        "socket_remaining_material_below_mm": kwargs["socket_bottom_mm"],
        "head_top_chamfer_radial_mm": kwargs["top_radial"],
        "head_top_chamfer_axial_mm": kwargs["top_axial"],
        "head_lower_chamfer_radial_mm": kwargs["lower_radial"],
        "head_lower_chamfer_axial_mm": kwargs["lower_axial"],
        "socket_entrance_chamfer_diameter_mm": kwargs["entrance_diameter"],
        "socket_entrance_chamfer_depth_mm": kwargs["entrance_depth"],
        "socket_entrance_cone_base_radius_mm": kwargs["entrance_cone_base_radius_mm"],
        "socket_entrance_cone_angle_deg": kwargs["entrance_cone_angle_deg"],
        "socket_entrance_cone_policy": "terminates_inside_inscribed_radius",
        "transition_radius_mm": kwargs["transition_radius_mm"],
        "transition_outer_diameter_mm": kwargs["transition_outer_mm"],
        "transition_envelope_diameter_mm": kwargs["envelope_mm"],
        "end_chamfer_length_mm": kwargs["end_length_mm"],
        "end_chamfer_angle_deg": kwargs["end_angle_deg"],
        "tip_diameter_mm": kwargs["tip_diameter_mm"],
        "fundamental_height_mm": metric_thread_dimensions(kwargs["diameter_mm"], kwargs["pitch_mm"]).fundamental_height_mm,
        "basic_pitch_diameter_mm": metric_thread_dimensions(kwargs["diameter_mm"], kwargs["pitch_mm"]).basic_pitch_diameter_mm,
        "internal_minor_diameter_mm": metric_thread_dimensions(kwargs["diameter_mm"], kwargs["pitch_mm"]).internal_minor_diameter_mm,
        "external_basic_minor_diameter_mm": metric_thread_dimensions(kwargs["diameter_mm"], kwargs["pitch_mm"]).external_basic_minor_diameter_mm,
        "external_design_minor_diameter_mm": metric_thread_dimensions(kwargs["diameter_mm"], kwargs["pitch_mm"]).external_design_minor_diameter_mm,
        "visual_profile_policy": "basic_external_flat_root_60deg" if visual_plan is not None else None,
        "visual_groove_count": visual_plan.groove_count if visual_plan is not None else None,
        "visual_groove_pitch_mm": kwargs["pitch_mm"] if visual_plan is not None else None,
        "visual_crest_diameter_mm": kwargs["diameter_mm"] if visual_plan is not None else None,
        "visual_region_length_mm": visual_plan.region_end_mm - visual_plan.region_start_mm if visual_plan is not None else None,
        "visual_groove_depth_mm": visual_plan.parameters.depth_mm if visual_plan is not None else None,
        "visual_root_diameter_mm": visual_plan.parameters.root_diameter_mm if visual_plan is not None else None,
        "visual_crest_width_mm": visual_plan.parameters.crest_width_mm if visual_plan is not None else None,
        "visual_root_width_mm": visual_plan.parameters.root_width_mm if visual_plan is not None else None,
        "visual_flank_axial_mm": visual_plan.parameters.flank_axial_mm if visual_plan is not None else None,
        "visual_included_flank_angle_deg": visual_plan.parameters.included_flank_angle_deg if visual_plan is not None else None,
        "visual_region_start_mm": visual_plan.region_start_mm if visual_plan is not None else None,
        "visual_region_end_mm": visual_plan.region_end_mm if visual_plan is not None else None,
        "visual_first_groove_center_mm": visual_plan.first_groove_center_mm if visual_plan is not None else None,
        "visual_last_groove_center_mm": visual_plan.last_groove_center_mm if visual_plan is not None else None,
        "visual_tail_length_mm": visual_plan.tail_length_mm if visual_plan is not None else None,
        "visual_tail_adjusted": visual_plan.tail_adjusted if visual_plan is not None else None,
        "visual_tail_policy": "merge_one_period_when_tail_below_2_percent_pitch" if visual_plan is not None else None,
        "visual_max_grooves": MAX_VISUAL_GROOVES if visual_plan is not None else None,
        "production_supported": resolved.production_supported,
        "dataset_id": resolved.standard.dataset_id,
        "standard_designation": resolved.standard.designation,
        "standard_edition": resolved.standard.edition,
        "notes": [
            "Synthetic socket-head geometry; not ISO 4762 or DIN 912 data.",
            "The socket bottom is a planar approximation; no drilling cone or broaching detail is modelled.",
            "External thread representations are non-helical envelopes or visual annular grooves.",
        ],
    }


__all__ = ["COORDINATE_SYSTEM", "SOCKET_VERTEX_START_DEG", "SocketHeadGeometry", "build_socket_head_fastener"]
