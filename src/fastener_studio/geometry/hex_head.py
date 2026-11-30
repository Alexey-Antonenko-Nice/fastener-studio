"""Independent simplified generator for external-hexagonal headed fasteners.

The generator consumes a :class:`~fastener_studio.domain.resolved.ResolvedFastener`
only. It never loads datasets, never resolves a standard, never substitutes a
missing dimension and never applies standard-specific formulas. Every numeric
input is either a resolved dimension or an explicit generator option.

M1.4.1 implements the ``simplified`` thread representation: a cylindrical
envelope at the nominal major thread diameter. M1.4.2 adds the ``visual``
representation: concentric annular grooves in the revolved profile. Neither is a
helical or functional thread; ``detailed`` is rejected.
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
from ..domain.resolved import ResolvedFastener
from .errors import (
    CadKernelFailure,
    InconsistentGeometryDimension,
    InvalidGeometry,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
)
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres, millidegrees_to_degrees
from .visual_thread import (
    MAX_VISUAL_GROOVES,
    POINT_EPSILON_MM,
    VisualGroovePlan,
    append_visual_profile_points,
    plan_visual_grooves,
)

#: The hexagonal head is modelled with two opposite wrenching flats parallel to
#: the YZ plane. Vertices are therefore placed every 60 degrees starting at 30
#: degrees; the width across flats along X then equals ``width_across_flats``.
HEX_VERTEX_START_DEG = 30.0

MIN_HEAD_CHAMFER_ANGLE_DEG = 5.0
MAX_HEAD_CHAMFER_ANGLE_DEG = 80.0
MIN_END_CHAMFER_ANGLE_DEG = 5.0
MAX_END_CHAMFER_ANGLE_DEG = 85.0

#: Numerical tolerance used only for geometric contract checks (millimetres).
GEOMETRY_CHECK_TOLERANCE_MM = 1e-6
#: Small axial overlap used only to make the lower/upper boolean robust. It is
#: hidden inside the head volume and does not change the finished envelope.
UNION_OVERLAP_MM = 1e-4

COORDINATE_SYSTEM = {
    "axis": "Z",
    "origin": "centre_of_bearing_face",
    "bearing_plane": "Z=0",
    "head_direction": "+Z",
    "body_direction": "-Z",
    "units": "mm",
}


@dataclass(frozen=True, slots=True)
class HexHeadGeometry:
    """One generated solid plus the exact inputs and derived geometry."""

    solid: Any
    metadata: Mapping[str, Any]


def _length_dimension(
    resolved: ResolvedFastener, key: str, *, required: bool = True
) -> float | None:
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


def _angle_dimension(
    resolved: ResolvedFastener, key: str, *, required: bool = False
) -> float | None:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_mdeg is None:
        if required:
            raise MissingGeometryDimension(
                f"Resolved fastener does not provide the angle {key!r}.",
                field=key,
                dataset_id=resolved.standard.dataset_id,
                details={"missing": [key]},
            )
        return None
    if dimension.kind != "angle":
        raise InconsistentGeometryDimension(
            f"Dimension {key!r} is not an angle.",
            field=key,
            dataset_id=resolved.standard.dataset_id,
        )
    return millidegrees_to_degrees(dimension.value_mdeg)


def _require_supported(
    resolved: ResolvedFastener, options: GeometryOptions
) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "This generator supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
            details={"category": resolved.category.value},
        )
    if resolved.variant.head != HeadGeometry.HEX.value:
        raise UnsupportedComponentGeometry(
            "This generator supports the external hexagonal head only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
            details={"head": resolved.variant.head},
        )
    if resolved.variant.drive != DriveType.EXTERNAL_HEX.value:
        raise UnsupportedComponentGeometry(
            "This generator supports the external hexagonal drive only; an external "
            "hexagon is not an internal recess.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
            details={"drive": resolved.variant.drive},
        )
    if resolved.length is None:
        raise MissingGeometryDimension(
            "A resolved length definition is required.",
            field="length",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length.reference != LengthReference.FROM_BEARING_FACE.value:
        raise UnsupportedComponentGeometry(
            "This generator requires length reference 'from_bearing_face'.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
            details={"reference": resolved.length.reference},
        )
    if resolved.thread is None:
        raise MissingGeometryDimension(
            "A resolved thread definition is required.",
            field="thread",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread.direction != ThreadDirection.RIGHT.value:
        raise UnsupportedComponentGeometry(
            "Only right-hand threads are supported.",
            field="thread.direction",
            dataset_id=resolved.standard.dataset_id,
            details={"direction": resolved.thread.direction},
        )
    if resolved.thread.coverage not in {
        ThreadCoverage.FULL.value,
        ThreadCoverage.PARTIAL.value,
    }:
        raise UnsupportedComponentGeometry(
            "Unsupported thread coverage.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
            details={"coverage": resolved.thread.coverage},
        )
    if options.thread_representation not in {
        ThreadRepresentation.SIMPLIFIED,
        ThreadRepresentation.VISUAL,
    }:
        # Defensive: GeometryOptions already refuses unsupported values.
        raise UnsupportedComponentGeometry(
            "Only simplified and visual thread representations are implemented.",
            field="thread_representation",
            dataset_id=resolved.standard.dataset_id,
        )


def _inconsistent(
    resolved: ResolvedFastener, message: str, *, field: str
) -> InconsistentGeometryDimension:
    return InconsistentGeometryDimension(
        message, field=field, dataset_id=resolved.standard.dataset_id
    )


def _ideal_corner_diameter(across_flats_mm: float) -> float:
    """Diameter of the ideal regular hexagon circumscribed about the flats."""

    return 2.0 * across_flats_mm / math.sqrt(3.0)


def _hexagon_points(across_flats_mm: float) -> list[tuple[float, float]]:
    radius = across_flats_mm / math.sqrt(3.0)
    points: list[tuple[float, float]] = []
    for index in range(6):
        angle = math.radians(HEX_VERTEX_START_DEG + 60.0 * index)
        points.append((radius * math.cos(angle), radius * math.sin(angle)))
    return points


def _revolve_profile(workplane: cq.Workplane) -> cq.Workplane:
    # In the XZ workplane local +Y is global +Z; the default axis is the
    # workplane normal through the local origin, i.e. the fastener axis.
    return workplane.close().revolve(360.0)


def _vector(radius: float, z_mm: float) -> cq.Vector:
    return cq.Vector(radius, 0.0, z_mm)


def _revolve_edges(edges: list[cq.Edge]) -> cq.Workplane:
    wire = cq.Wire.assembleEdges(edges)
    face = cq.Face.makeFromWires(wire)
    solid = cq.Solid.revolve(
        face, 360.0, cq.Vector(0.0, 0.0, 0.0), cq.Vector(0.0, 0.0, 1.0)
    )
    return cq.Workplane("XY").add(solid)


def _revolve_segments(
    segments: list[tuple], start_point: tuple[float, float]
) -> cq.Workplane:
    """Revolve a single profile wire built from straight segments and arcs.

    Building one edge list (instead of a deep chain of Workplane operations)
    keeps long visual profiles robust and avoids CadQuery parent-chain recursion.
    """

    edges: list[cq.Edge] = []
    current = start_point
    for segment in segments:
        if segment[0] == "line":
            endpoint = segment[1]
            if (
                abs(endpoint[0] - current[0]) <= POINT_EPSILON_MM
                and abs(endpoint[1] - current[1]) <= POINT_EPSILON_MM
            ):
                continue
            edges.append(
                cq.Edge.makeLine(_vector(*current), _vector(*endpoint))
            )
            current = endpoint
        else:
            _, arc_start, midpoint, endpoint = segment
            edges.append(
                cq.Edge.makeThreePointArc(
                    _vector(*arc_start), _vector(*midpoint), _vector(*endpoint)
                )
            )
            current = endpoint
    if (
        abs(current[0] - start_point[0]) > POINT_EPSILON_MM
        or abs(current[1] - start_point[1]) > POINT_EPSILON_MM
    ):
        edges.append(cq.Edge.makeLine(_vector(*current), _vector(*start_point)))
    return _revolve_edges(edges)


def _revolve_points(points: list[tuple[float, float]]) -> cq.Workplane:
    edges: list[cq.Edge] = []
    for first, second in zip(points, points[1:]):
        edges.append(cq.Edge.makeLine(_vector(*first), _vector(*second)))
    if len(points) > 2 and (
        abs(points[-1][0] - points[0][0]) > POINT_EPSILON_MM
        or abs(points[-1][1] - points[0][1]) > POINT_EPSILON_MM
    ):
        edges.append(cq.Edge.makeLine(_vector(*points[-1]), _vector(*points[0])))
    return _revolve_edges(edges)


def _build_lower_solid(
    *,
    diameter_mm: float,
    length_mm: float,
    threaded_length_mm: float,
    shank_diameter_mm: float | None,
    partial: bool,
    transition_radius_mm: float | None,
    bearing_face_diameter_mm: float | None,
    bearing_face_height_mm: float | None,
    end_chamfer_length_mm: float | None,
    end_chamfer_angle_deg: float | None,
    across_flats_mm: float,
    visual_plan: VisualGroovePlan | None = None,
) -> cq.Workplane:
    body_radius = diameter_mm / 2.0
    top_body_radius = (
        shank_diameter_mm / 2.0 if partial and shank_diameter_mm is not None else body_radius
    )
    thread_top_z = -length_mm + threaded_length_mm
    segments: list[tuple] = []
    last_point = (0.0, -length_mm)

    def line_to(radius: float, z_mm: float) -> None:
        nonlocal last_point
        if (
            abs(radius - last_point[0]) <= POINT_EPSILON_MM
            and abs(z_mm - last_point[1]) <= POINT_EPSILON_MM
        ):
            return
        segments.append(("line", (radius, z_mm)))
        last_point = (radius, z_mm)

    def arc_to(midpoint: tuple[float, float], end_point: tuple[float, float]) -> None:
        nonlocal last_point
        segments.append(("arc", last_point, midpoint, end_point))
        last_point = end_point

    if end_chamfer_length_mm is not None and end_chamfer_angle_deg is not None:
        tip_radius = body_radius - end_chamfer_length_mm * math.tan(
            math.radians(end_chamfer_angle_deg)
        )
        line_to(tip_radius, -length_mm)
        line_to(body_radius, -length_mm + end_chamfer_length_mm)
    else:
        line_to(body_radius, -length_mm)

    if visual_plan is not None:
        points = append_visual_profile_points([], visual_plan, body_radius)
        for radius, z_mm in points:
            line_to(radius, z_mm)
    else:
        line_to(body_radius, thread_top_z)

    if partial:
        if top_body_radius != body_radius:
            line_to(top_body_radius, thread_top_z)
        if transition_radius_mm is not None:
            radius = transition_radius_mm
            line_to(top_body_radius, -radius)
            midpoint = (
                top_body_radius + radius * (1.0 - math.sqrt(0.5)),
                -radius + radius * math.sqrt(0.5),
            )
            arc_to(midpoint, (top_body_radius + radius, 0.0))
        else:
            line_to(top_body_radius, 0.0)
    else:
        if transition_radius_mm is not None:
            radius = transition_radius_mm
            line_to(body_radius, -radius)
            midpoint = (
                body_radius + radius * (1.0 - math.sqrt(0.5)),
                -radius + radius * math.sqrt(0.5),
            )
            arc_to(midpoint, (body_radius + radius, 0.0))
        else:
            line_to(body_radius, 0.0)

    if bearing_face_diameter_mm is not None and bearing_face_height_mm is not None:
        line_to(bearing_face_diameter_mm / 2.0, 0.0)
        line_to(
            bearing_face_diameter_mm / 2.0,
            bearing_face_height_mm + UNION_OVERLAP_MM,
        )
        line_to(0.0, bearing_face_height_mm + UNION_OVERLAP_MM)
    else:
        # The upper head supplies the hexagonal bearing-plane disk beyond the
        # body radius. Extend only a central cylinder strictly inside the head
        # inradius so the boolean has overlap without a tangent/flat degeneracy.
        overlap_radius = min(
            top_body_radius, across_flats_mm / 2.0 - UNION_OVERLAP_MM
        )
        line_to(overlap_radius, 0.0)
        line_to(overlap_radius, UNION_OVERLAP_MM)
        line_to(0.0, UNION_OVERLAP_MM)
    return _revolve_segments(segments, (0.0, -length_mm))


def _build_upper_solid(
    *,
    across_flats_mm: float,
    head_height_mm: float,
    bearing_face_height_mm: float | None,
    chamfer_depth_mm: float | None,
) -> cq.Workplane:
    base_z = bearing_face_height_mm or 0.0
    corner_radius = across_flats_mm / math.sqrt(3.0)
    points: list[tuple[float, float]] = [(0.0, base_z), (corner_radius, base_z)]
    if chamfer_depth_mm is not None:
        points.extend(
            [
                (corner_radius, head_height_mm - chamfer_depth_mm),
                (across_flats_mm / 2.0, head_height_mm),
                (0.0, head_height_mm),
            ]
        )
    else:
        points.extend(
            [
                (corner_radius, head_height_mm),
                (0.0, head_height_mm),
            ]
        )
    return _revolve_points(points)


def _hex_prism(across_flats_mm: float, base_z: float, top_z: float) -> cq.Workplane:
    points = _hexagon_points(across_flats_mm)
    prism = (
        cq.Workplane("XY")
        .polyline(points)
        .close()
        .extrude(top_z - base_z)
    )
    if base_z:
        prism = prism.translate((0.0, 0.0, base_z))
    return prism


def build_hex_head_fastener(
    resolved: ResolvedFastener,
    options: GeometryOptions | None = None,
) -> HexHeadGeometry:
    """Build one simplified external-hexagonal headed fastener.

    The returned solid is deliberately **not** centred and not translated: the
    bearing-face centre is the origin, the head occupies ``0 <= Z <= k`` and the
    body occupies ``-L <= Z <= 0``.
    """

    options = options or GeometryOptions()
    _require_supported(resolved, options)
    assert resolved.thread is not None
    assert resolved.length is not None

    across_flats = _length_dimension(resolved, "width_across_flats")
    head_height = _length_dimension(resolved, "head_height")
    assert across_flats is not None and head_height is not None

    diameter_mm = micrometres_to_millimetres(resolved.thread.diameter_um)
    pitch_mm = micrometres_to_millimetres(resolved.thread.pitch_um)
    length_mm = micrometres_to_millimetres(resolved.length.nominal_um)
    if min(diameter_mm, pitch_mm, length_mm) <= 0:
        raise _inconsistent(
            resolved,
            "Nominal diameter, pitch and length must all be positive.",
            field="thread",
        )

    coverage = resolved.thread.coverage
    partial = coverage == ThreadCoverage.PARTIAL.value
    if partial:
        if resolved.thread.threaded_length_um is None:
            raise MissingGeometryDimension(
                "Partial thread coverage requires a resolved threaded_length.",
                field="thread.threaded_length",
                dataset_id=resolved.standard.dataset_id,
            )
        threaded_length_mm = micrometres_to_millimetres(
            resolved.thread.threaded_length_um
        )
    else:
        threaded_length_mm = length_mm
    if not (0 < threaded_length_mm <= length_mm):
        raise _inconsistent(
            resolved,
            "The threaded length must be positive and no longer than the nominal length.",
            field="thread.threaded_length",
        )

    shank_diameter_mm = _length_dimension(resolved, "shank_diameter", required=False)
    if partial and shank_diameter_mm is None:
        raise MissingGeometryDimension(
            "Partial thread coverage requires an explicit resolved shank diameter; "
            "the generator does not invent one.",
            field="shank_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if shank_diameter_mm is not None and not (0 < shank_diameter_mm):
        raise _inconsistent(
            resolved,
            "shank_diameter must be positive.",
            field="shank_diameter",
        )

    bearing_diameter_mm = _length_dimension(
        resolved, "bearing_face_diameter", required=False
    )
    bearing_height_mm = _length_dimension(
        resolved, "bearing_face_height", required=False
    )
    if (bearing_diameter_mm is None) != (bearing_height_mm is None):
        raise _inconsistent(
            resolved,
            "bearing_face_diameter and bearing_face_height must be resolved together.",
            field="bearing_face_diameter",
        )
    if bearing_diameter_mm is not None and bearing_height_mm is not None:
        if bearing_diameter_mm >= across_flats:
            raise _inconsistent(
                resolved,
                "The circular bearing face must be smaller than width_across_flats.",
                field="bearing_face_diameter",
            )
        if bearing_diameter_mm <= diameter_mm:
            raise _inconsistent(
                resolved,
                "The bearing face must be larger than the nominal body diameter.",
                field="bearing_face_diameter",
            )
        if not (0 < bearing_height_mm < head_height):
            raise _inconsistent(
                resolved,
                "The bearing feature height must be positive and smaller than the "
                "overall head height.",
                field="bearing_face_height",
            )

    if shank_diameter_mm is not None:
        fit_limit = (
            bearing_diameter_mm if bearing_diameter_mm is not None else across_flats
        )
        if shank_diameter_mm > fit_limit:
            raise _inconsistent(
                resolved,
                "The unthreaded shank must fit inside the bearing face or the head width.",
                field="shank_diameter",
            )

    chamfer_angle_deg = _angle_dimension(resolved, "head_chamfer_angle_deg")
    chamfer_depth_mm: float | None = None
    if chamfer_angle_deg is not None:
        if not (
            MIN_HEAD_CHAMFER_ANGLE_DEG
            <= chamfer_angle_deg
            <= MAX_HEAD_CHAMFER_ANGLE_DEG
        ):
            raise _inconsistent(
                resolved,
                "The head chamfer angle must be between "
                f"{MIN_HEAD_CHAMFER_ANGLE_DEG:g} and "
                f"{MAX_HEAD_CHAMFER_ANGLE_DEG:g} degrees from the head top plane.",
                field="head_chamfer_angle_deg",
            )
        radial_difference = (_ideal_corner_diameter(across_flats) - across_flats) / 2.0
        chamfer_depth_mm = radial_difference * math.tan(math.radians(chamfer_angle_deg))
        available = head_height - (bearing_height_mm or 0.0)
        if not (0 < chamfer_depth_mm < available):
            raise _inconsistent(
                resolved,
                "The requested head chamfer does not fit the available head height.",
                field="head_chamfer_angle_deg",
            )

    transition_radius_mm = _length_dimension(
        resolved, "transition_radius", required=False
    )
    envelope_mm = _length_dimension(
        resolved, "transition_envelope_diameter", required=False
    )
    transition_outer_mm: float | None = None
    if envelope_mm is not None and transition_radius_mm is None:
        raise _inconsistent(
            resolved,
            "A transition envelope requires a transition radius.",
            field="transition_envelope_diameter",
        )
    if transition_radius_mm is not None:
        if transition_radius_mm <= 0:
            raise _inconsistent(
                resolved,
                "The transition radius must be positive.",
                field="transition_radius",
            )
        if transition_radius_mm >= length_mm:
            raise _inconsistent(
                resolved,
                "The transition radius must be shorter than the nominal length.",
                field="transition_radius",
            )
        top_radius = (
            shank_diameter_mm / 2.0
            if partial and shank_diameter_mm is not None
            else diameter_mm / 2.0
        )
        transition_outer_mm = 2.0 * (top_radius + transition_radius_mm)
        limit = (
            bearing_diameter_mm if bearing_diameter_mm is not None else across_flats
        )
        assert limit is not None
        if transition_outer_mm > limit:
            raise _inconsistent(
                resolved,
                "The under-head transition would exceed the bearing face or head width.",
                field="transition_radius",
            )
        if envelope_mm is not None:
            base_diameter = max(diameter_mm, shank_diameter_mm or diameter_mm)
            if not (base_diameter <= envelope_mm <= limit):
                raise _inconsistent(
                    resolved,
                    "The transition envelope must lie between the body diameter and "
                    "the bearing face or head width.",
                    field="transition_envelope_diameter",
                )
            if transition_outer_mm > envelope_mm:
                raise _inconsistent(
                    resolved,
                    "The under-head transition exceeds the declared transition envelope.",
                    field="transition_radius",
                )
        if partial and threaded_length_mm > length_mm - transition_radius_mm:
            raise _inconsistent(
                resolved,
                "The unthreaded shank is shorter than the under-head transition radius.",
                field="threaded_length",
            )

    end_chamfer_length_mm = _length_dimension(
        resolved, "end_chamfer_length", required=False
    )
    end_chamfer_angle_deg = _angle_dimension(
        resolved, "end_chamfer_angle_deg", required=False
    )
    tip_diameter_mm: float | None = None
    if (end_chamfer_length_mm is None) != (end_chamfer_angle_deg is None):
        raise _inconsistent(
            resolved,
            "The end chamfer length and angle must be resolved together.",
            field="end_chamfer_length",
        )
    if end_chamfer_length_mm is not None and end_chamfer_angle_deg is not None:
        if not (
            MIN_END_CHAMFER_ANGLE_DEG
            <= end_chamfer_angle_deg
            <= MAX_END_CHAMFER_ANGLE_DEG
        ):
            raise _inconsistent(
                resolved,
                "The end chamfer angle must be between "
                f"{MIN_END_CHAMFER_ANGLE_DEG:g} and "
                f"{MAX_END_CHAMFER_ANGLE_DEG:g} degrees from the fastener axis.",
                field="end_chamfer_angle_deg",
            )
        if not (0 < end_chamfer_length_mm < length_mm):
            raise _inconsistent(
                resolved,
                "The end chamfer length must be positive and shorter than the nominal length.",
                field="end_chamfer_length",
            )
        if end_chamfer_length_mm >= threaded_length_mm:
            raise _inconsistent(
                resolved,
                "The end chamfer must fit inside the nominal threaded region.",
                field="end_chamfer_length",
            )
        tip_radius = diameter_mm / 2.0 - end_chamfer_length_mm * math.tan(
            math.radians(end_chamfer_angle_deg)
        )
        if tip_radius <= 0:
            raise _inconsistent(
                resolved,
                "The end chamfer removes the whole body diameter before the tip.",
                field="end_chamfer_length",
            )
        tip_diameter_mm = 2.0 * tip_radius

    visual_plan: VisualGroovePlan | None = None
    if options.thread_representation is ThreadRepresentation.VISUAL:
        visual_start = -length_mm + (end_chamfer_length_mm or 0.0)
        visual_end = -length_mm + threaded_length_mm
        if transition_radius_mm is not None:
            visual_end = min(visual_end, -transition_radius_mm)
        visual_plan = plan_visual_grooves(
            diameter_mm,
            pitch_mm,
            visual_start,
            visual_end,
        )

    try:
        lower = _build_lower_solid(
            diameter_mm=diameter_mm,
            length_mm=length_mm,
            threaded_length_mm=threaded_length_mm,
            shank_diameter_mm=shank_diameter_mm,
            partial=partial,
            transition_radius_mm=transition_radius_mm,
            bearing_face_diameter_mm=bearing_diameter_mm,
            bearing_face_height_mm=bearing_height_mm,
            end_chamfer_length_mm=end_chamfer_length_mm,
            end_chamfer_angle_deg=end_chamfer_angle_deg,
            across_flats_mm=across_flats,
            visual_plan=visual_plan,
        )
        upper = _build_upper_solid(
            across_flats_mm=across_flats,
            head_height_mm=head_height,
            bearing_face_height_mm=bearing_height_mm,
            chamfer_depth_mm=chamfer_depth_mm,
        )
        prism = _hex_prism(
            across_flats,
            base_z=bearing_height_mm or 0.0,
            top_z=head_height,
        )
        upper = upper.intersect(prism)
        combined = lower.union(upper)
        shape = combined.val()
    except Exception as exc:  # noqa: BLE001 - kernel failures must be structured
        raise CadKernelFailure(
            "The CAD kernel failed while constructing the hexagonal fastener.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = shape.Solids()
    if len(solids) != 1 or not shape.isValid():
        raise InvalidGeometry(
            "The generator did not produce exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(shape.isValid())},
        )
    volume = float(shape.Volume())
    if volume <= 0:
        raise InvalidGeometry(
            "The generated solid has no positive volume.",
            dataset_id=resolved.standard.dataset_id,
            details={"volume_mm3": volume},
        )

    box = shape.BoundingBox()
    ideal_corner = _ideal_corner_diameter(across_flats)
    checks = {
        "zmin": (box.zmin, -length_mm),
        "zmax": (box.zmax, head_height),
        "xlen": (box.xlen, across_flats),
        "ylen": (box.ylen, ideal_corner),
    }
    for name, (actual, expected) in checks.items():
        if abs(actual - expected) > GEOMETRY_CHECK_TOLERANCE_MM:
            raise InvalidGeometry(
                f"Generated bounding box check {name!r} failed.",
                dataset_id=resolved.standard.dataset_id,
                details={
                    "check": name,
                    "actual": actual,
                    "expected": expected,
                    "tolerance_mm": GEOMETRY_CHECK_TOLERANCE_MM,
                },
            )

    metadata: dict[str, Any] = {
        "generator": "hex_head_fastener",
        "units": "mm",
        "coordinate_system": dict(COORDINATE_SYSTEM),
        "hex_orientation_deg": HEX_VERTEX_START_DEG,
        "thread_representation": options.thread_representation.value,
        "requested_thread_representation": options.thread_representation.value,
        "actual_thread_representation": options.thread_representation.value,
        "thread_envelope": (
            "nominal_major_diameter"
            if visual_plan is None
            else "nominal_major_diameter_with_annular_visual_grooves"
        ),
        "non_helical": True,
        "functional_thread": False,
        "visual_profile_policy": (
            None
            if visual_plan is None
            else "truncated_60_degree_annular_grooves_visual_convention"
        ),
        "visual_runout_policy": (
            None if visual_plan is None else "not_applied_non_functional_visual_profile"
        ),
        "thread_coverage": coverage,
        "threaded_length_mm": threaded_length_mm,
        "threaded_region_length_mm": threaded_length_mm,
        "fully_formed_thread_length_mm": None,
        "incomplete_thread_length_mm": None,
        "thread_runout_mm": (
            micrometres_to_millimetres(resolved.dimensions["thread_runout"].value_um)
            if resolved.dimensions.get("thread_runout") is not None
            and resolved.dimensions["thread_runout"].value_um is not None
            else None
        ),
        "unthreaded_length_mm": max(0.0, length_mm - threaded_length_mm),
        "unthreaded_diameter_mm": shank_diameter_mm if partial else None,
        "nominal_major_diameter_mm": diameter_mm,
        "pitch_mm": pitch_mm,
        "length_mm": length_mm,
        "head_height_mm": head_height,
        "width_across_flats_mm": across_flats,
        "ideal_corner_diameter_mm": ideal_corner,
        "ideal_corner_diameter_basis": "regular_hexagon_from_width_across_flats",
        "standard_minimum_corner_limit_mm": None,
        "standard_corner_limit_status": "deferred_schema_not_supported",
        "head_chamfer_angle_deg": chamfer_angle_deg,
        "head_chamfer_angle_from_axis_deg": (
            90.0 - chamfer_angle_deg if chamfer_angle_deg is not None else None
        ),
        "head_chamfer_depth_mm": chamfer_depth_mm,
        "head_top_face_diameter_mm": across_flats if chamfer_depth_mm is not None else None,
        "bearing_face_diameter_mm": bearing_diameter_mm,
        "bearing_face_height_mm": bearing_height_mm,
        "transition_radius_mm": transition_radius_mm,
        "transition_outer_diameter_mm": transition_outer_mm,
        "transition_envelope_diameter_mm": envelope_mm,
        "end_chamfer_length_mm": end_chamfer_length_mm,
        "end_chamfer_angle_deg": end_chamfer_angle_deg,
        "tip_diameter_mm": tip_diameter_mm,
        "visual_groove_count": (
            visual_plan.groove_count if visual_plan is not None else None
        ),
        "visual_groove_pitch_mm": pitch_mm if visual_plan is not None else None,
        "visual_crest_diameter_mm": diameter_mm if visual_plan is not None else None,
        "visual_region_length_mm": (
            visual_plan.region_end_mm - visual_plan.region_start_mm
            if visual_plan is not None
            else None
        ),
        "visual_groove_depth_mm": (
            visual_plan.parameters.depth_mm if visual_plan is not None else None
        ),
        "visual_root_diameter_mm": (
            visual_plan.parameters.root_diameter_mm
            if visual_plan is not None
            else None
        ),
        "visual_crest_width_mm": (
            visual_plan.parameters.crest_width_mm
            if visual_plan is not None
            else None
        ),
        "visual_root_width_mm": (
            visual_plan.parameters.root_width_mm
            if visual_plan is not None
            else None
        ),
        "visual_flank_axial_mm": (
            visual_plan.parameters.flank_axial_mm
            if visual_plan is not None
            else None
        ),
        "visual_included_flank_angle_deg": (
            visual_plan.parameters.included_flank_angle_deg
            if visual_plan is not None
            else None
        ),
        "visual_region_start_mm": (
            visual_plan.region_start_mm if visual_plan is not None else None
        ),
        "visual_region_end_mm": (
            visual_plan.region_end_mm if visual_plan is not None else None
        ),
        "visual_first_groove_center_mm": (
            visual_plan.first_groove_center_mm
            if visual_plan is not None
            else None
        ),
        "visual_last_groove_center_mm": (
            visual_plan.last_groove_center_mm
            if visual_plan is not None
            else None
        ),
        "visual_tail_length_mm": (
            visual_plan.tail_length_mm if visual_plan is not None else None
        ),
        "visual_tail_adjusted": (
            visual_plan.tail_adjusted if visual_plan is not None else None
        ),
        "visual_tail_policy": (
            "merge_one_period_when_tail_below_2_percent_pitch"
            if visual_plan is not None
            else None
        ),
        "visual_max_grooves": MAX_VISUAL_GROOVES if visual_plan is not None else None,
        "production_supported": resolved.production_supported,
        "dataset_id": resolved.standard.dataset_id,
        "standard_designation": resolved.standard.designation,
        "standard_edition": resolved.standard.edition,
        "notes": [
            "threaded_length_mm and threaded_region_length_mm are the nominal threaded "
            "region, not the length of usable fully formed thread.",
            "Simplified thread representation is a cylindrical envelope at the nominal "
            "major diameter; it is not a fully formed thread.",
            "Fully formed thread length and incomplete-thread/runout lengths are not "
            "calculated because the resolved input does not provide sufficient data.",
            "Identical simplified solids can represent different thread coverage: the "
            "threaded and unthreaded lengths are recorded in metadata.",
        ],
    }
    return HexHeadGeometry(solid=shape, metadata=metadata)


__all__ = [
    "COORDINATE_SYSTEM",
    "GEOMETRY_CHECK_TOLERANCE_MM",
    "HEX_VERTEX_START_DEG",
    "HexHeadGeometry",
    "MAX_END_CHAMFER_ANGLE_DEG",
    "MAX_HEAD_CHAMFER_ANGLE_DEG",
    "MIN_END_CHAMFER_ANGLE_DEG",
    "MIN_HEAD_CHAMFER_ANGLE_DEG",
    "build_hex_head_fastener",
]
