"""Independent rounded button-head socket screw generator.

The head is an analytical rotationally symmetric profile: a short cylindrical
outer rim followed by an elliptical crown and an explicit flat top plateau. An
internal regular-hexagonal socket is cut from the plateau. The lower body and
external thread reuse ``geometry.external_body``.

All dimensions are synthetic fixture inputs. No ISO 7380-1/2 dimensional table
is embedded and no manufacturing conformity is claimed.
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
from .external_body import UNION_OVERLAP_MM, build_external_body, revolve_edges, vector
from .options import GeometryOptions, ThreadRepresentation
from .socket_head import (
    GEOMETRY_CHECK_TOLERANCE_MM,
    MIN_WALL_EPSILON_MM,
    SOCKET_ENTRANCE_CONE_INSET_MM,
    SOCKET_VERTEX_START_DEG,
    _angle,
    _hex_points,
    _inconsistent,
    _length,
)
from .units import micrometres_to_millimetres
from .visual_thread import MAX_VISUAL_GROOVES, VisualGroovePlan, plan_visual_grooves

MIN_BUTTON_RIM_MM = 1e-6

COORDINATE_SYSTEM = {
    "axis": "Z",
    "origin": "centre_of_bearing_face",
    "bearing_plane": "Z=0",
    "head_direction": "+Z",
    "body_direction": "-Z",
    "units": "mm",
}


@dataclass(frozen=True, slots=True)
class ButtonHeadGeometry:
    solid: Any
    metadata: Mapping[str, Any]


def _require_supported(resolved: ResolvedFastener, options: GeometryOptions) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "This generator supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head not in {
        HeadGeometry.BUTTON.value,
        HeadGeometry.FLANGED_BUTTON.value,
    }:
        raise UnsupportedComponentGeometry(
            "This generator supports rounded button heads only.",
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
    unsupported = {
        "width_across_flats",
        "bearing_face_diameter",
        "bearing_face_height",
        "head_chamfer_angle_deg",
        "countersink_angle_deg",
        "head_top_chamfer_radial",
        "head_top_chamfer_axial",
        "head_lower_chamfer_radial",
        "head_lower_chamfer_axial",
    }
    present = sorted(
        key
        for key in unsupported
        if key in resolved.dimensions
        and (
            resolved.dimensions[key].value_um is not None
            or resolved.dimensions[key].value_mdeg is not None
            or resolved.dimensions[key].nominal is not None
        )
    )
    if present:
        raise UnsupportedComponentGeometry(
            "The button-head generator does not accept cylindrical/chamfer profile dimensions.",
            field=present[0],
            dataset_id=resolved.standard.dataset_id,
            details={"unsupported_dimensions": present},
        )
    flanged = resolved.variant.head == HeadGeometry.FLANGED_BUTTON.value
    flange_keys = ("flange_diameter", "flange_thickness")
    flange_present = [
        key for key in flange_keys
        if key in resolved.dimensions
        and (
            resolved.dimensions[key].value_um is not None
            or resolved.dimensions[key].nominal is not None
        )
    ]
    if flanged and len(flange_present) != 2:
        raise MissingGeometryDimension(
            "The flanged button head requires flange_diameter and flange_thickness.",
            field="flange_diameter",
            dataset_id=resolved.standard.dataset_id,
            details={"missing": [key for key in flange_keys if key not in flange_present]},
        )
    if not flanged and flange_present:
        raise UnsupportedComponentGeometry(
            "Flange dimensions are only valid for the flanged_button head.",
            field=flange_present[0],
            dataset_id=resolved.standard.dataset_id,
            details={"unsupported_dimensions": flange_present},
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
            resolved, f"{first} and {second} must be declared together.", field=field
        )
    return a, b


def _button_outer_radius(
    z_mm: float,
    *,
    head_radius_mm: float,
    head_height_mm: float,
    rim_mm: float,
    plateau_radius_mm: float,
    collar_radius_mm: float | None = None,
    collar_thickness_mm: float = 0.0,
) -> float:
    if collar_radius_mm is not None and z_mm <= collar_thickness_mm:
        return collar_radius_mm
    start = collar_thickness_mm + rim_mm
    if z_mm <= start:
        return head_radius_mm
    if z_mm >= head_height_mm:
        return plateau_radius_mm
    t = (z_mm - start) / (head_height_mm - start)
    return plateau_radius_mm + (head_radius_mm - plateau_radius_mm) * math.sqrt(max(0.0, 1.0 - t * t))


def _minimum_remaining_wall(
    *,
    head_radius_mm: float,
    head_height_mm: float,
    rim_mm: float,
    plateau_radius_mm: float,
    socket_corner_radius_mm: float,
    socket_bottom_mm: float,
    entrance_radius_mm: float | None,
    entrance_depth_mm: float | None,
    collar_radius_mm: float | None = None,
    collar_thickness_mm: float = 0.0,
) -> float:
    boundaries = {socket_bottom_mm, head_height_mm, collar_thickness_mm + rim_mm}
    if entrance_depth_mm is not None:
        boundaries.add(head_height_mm - entrance_depth_mm)
    ordered = sorted(boundaries)
    samples = set(ordered)
    samples.update((a + b) / 2.0 for a, b in zip(ordered, ordered[1:]))
    minimum = float("inf")
    for z_mm in samples:
        if entrance_radius_mm is not None and entrance_depth_mm is not None and z_mm > head_height_mm - entrance_depth_mm:
            cavity = socket_corner_radius_mm + (
                entrance_radius_mm - socket_corner_radius_mm
            ) * ((z_mm - (head_height_mm - entrance_depth_mm)) / entrance_depth_mm)
        else:
            cavity = socket_corner_radius_mm
        outer = _button_outer_radius(
            z_mm,
            head_radius_mm=head_radius_mm,
            head_height_mm=head_height_mm,
            rim_mm=rim_mm,
            plateau_radius_mm=plateau_radius_mm,
            collar_radius_mm=collar_radius_mm,
            collar_thickness_mm=collar_thickness_mm,
        )
        minimum = min(minimum, outer - cavity)
    return minimum


def _button_profile(
    *,
    head_radius_mm: float,
    head_height_mm: float,
    rim_mm: float,
    plateau_radius_mm: float,
    collar_radius_mm: float | None = None,
    collar_thickness_mm: float = 0.0,
) -> cq.Workplane:
    """Revolve a continuous wire: optional collar, rim, exact ellipse, plateau.

    The crown is a single exact ellipse arc. Its tangent is vertical at the rim
    and horizontal at the plateau; no intermediate profile vertices are used.
    """

    radial = head_radius_mm - plateau_radius_mm
    crown_start = collar_thickness_mm + rim_mm
    axial = head_height_mm - crown_start
    edges: list[cq.Edge] = []
    if collar_radius_mm is not None:
        edges.extend(
            [
                cq.Edge.makeLine(vector(0.0, 0.0), vector(collar_radius_mm, 0.0)),
                cq.Edge.makeLine(vector(collar_radius_mm, 0.0), vector(collar_radius_mm, collar_thickness_mm)),
                cq.Edge.makeLine(vector(collar_radius_mm, collar_thickness_mm), vector(head_radius_mm, collar_thickness_mm)),
                cq.Edge.makeLine(vector(head_radius_mm, collar_thickness_mm), vector(head_radius_mm, crown_start)),
            ]
        )
    else:
        edges.extend(
            [
                cq.Edge.makeLine(vector(0.0, 0.0), vector(head_radius_mm, 0.0)),
                cq.Edge.makeLine(vector(head_radius_mm, 0.0), vector(head_radius_mm, crown_start)),
            ]
        )
    edges.extend(
        [
            cq.Edge.makeEllipse(
                radial,
                axial,
                cq.Vector(plateau_radius_mm, 0.0, crown_start),
                cq.Vector(0.0, -1.0, 0.0),
                cq.Vector(1.0, 0.0, 0.0),
                0.0,
                90.0,
            ),
            cq.Edge.makeLine(vector(plateau_radius_mm, head_height_mm), vector(0.0, head_height_mm)),
            cq.Edge.makeLine(vector(0.0, head_height_mm), vector(0.0, 0.0)),
        ]
    )
    return revolve_edges(edges)


def build_button_head_fastener(
    resolved: ResolvedFastener, options: GeometryOptions | None = None
) -> ButtonHeadGeometry:
    options = options or GeometryOptions()
    _require_supported(resolved, options)
    assert resolved.thread is not None and resolved.length is not None

    diameter_mm = micrometres_to_millimetres(resolved.thread.diameter_um)
    pitch_mm = micrometres_to_millimetres(resolved.thread.pitch_um)
    length_mm = micrometres_to_millimetres(resolved.length.nominal_um)
    head_diameter_mm = _length(resolved, "head_diameter")
    head_height_mm = _length(resolved, "head_height")
    rim_mm = _length(resolved, "button_rim_height")
    plateau_diameter_mm = _length(resolved, "head_top_plateau_diameter")
    socket_waf_mm = _length(resolved, "drive_recess_across_flats")
    socket_depth_mm = _length(resolved, "drive_recess_depth")
    flanged = resolved.variant.head == HeadGeometry.FLANGED_BUTTON.value
    flange_diameter_mm = _length(resolved, "flange_diameter", required=False) if flanged else None
    flange_thickness_mm = _length(resolved, "flange_thickness", required=False) if flanged else None
    if flanged and (flange_diameter_mm is None or flange_thickness_mm is None):
        raise MissingGeometryDimension(
            "The flanged button head requires flange_diameter and flange_thickness.",
            field="flange_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    assert all(
        value is not None
        for value in (
            head_diameter_mm,
            head_height_mm,
            rim_mm,
            plateau_diameter_mm,
            socket_waf_mm,
            socket_depth_mm,
        )
    )
    if min(
        diameter_mm,
        pitch_mm,
        length_mm,
        head_diameter_mm,
        head_height_mm,
        rim_mm,
        plateau_diameter_mm,
        socket_waf_mm,
        socket_depth_mm,
        *((flange_diameter_mm, flange_thickness_mm) if flanged else ()),
    ) <= 0:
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

    entrance_diameter, entrance_depth = _optional_pair(
        resolved,
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
        field="socket_entrance_chamfer_diameter",
    )
    head_radius = head_diameter_mm / 2.0
    plateau_radius = plateau_diameter_mm / 2.0
    collar_radius = (flange_diameter_mm / 2.0) if flanged else None
    crown_start = (flange_thickness_mm or 0.0) + rim_mm
    if flanged and flange_diameter_mm is not None and flange_diameter_mm <= head_diameter_mm:
        raise _inconsistent(resolved, "flange_diameter must exceed the rounded head diameter.", "flange_diameter")
    if head_diameter_mm <= max(diameter_mm, shank_diameter_mm or 0.0):
        raise _inconsistent(resolved, "The button head must be larger than the body/shank diameter.", "head_diameter")
    if rim_mm <= MIN_BUTTON_RIM_MM or rim_mm >= head_height_mm:
        raise _inconsistent(resolved, "button_rim_height must be positive and smaller than the head height.", "button_rim_height")
    if flanged and flange_thickness_mm is not None:
        if flange_thickness_mm <= 0 or flange_thickness_mm >= head_height_mm:
            raise _inconsistent(resolved, "flange_thickness must be positive and smaller than the total head height.", "flange_thickness")
        if crown_start >= head_height_mm:
            raise _inconsistent(resolved, "The crown start must remain below the total head height.", "button_rim_height")
    if plateau_diameter_mm >= head_diameter_mm:
        raise _inconsistent(resolved, "head_top_plateau_diameter must be smaller than head_diameter.", "head_top_plateau_diameter")

    corner_radius = socket_waf_mm / math.sqrt(3.0)
    corner_diameter = 2.0 * corner_radius
    if corner_radius >= plateau_radius:
        raise _inconsistent(resolved, "The socket corners exceed the flat top plateau.", "drive_recess_across_flats")
    if socket_depth_mm >= head_height_mm:
        raise _inconsistent(resolved, "The socket depth must be smaller than the head height.", "drive_recess_depth")
    socket_bottom = head_height_mm - socket_depth_mm
    if socket_bottom <= 0:
        raise _inconsistent(resolved, "The socket would penetrate the bearing plane.", "drive_recess_depth")
    if entrance_diameter is not None and entrance_depth is not None:
        if entrance_depth <= 0 or entrance_depth >= socket_depth_mm:
            raise _inconsistent(resolved, "The socket entrance chamfer depth must be positive and smaller than the socket depth.", "socket_entrance_chamfer_depth")
        if entrance_diameter <= corner_diameter:
            raise _inconsistent(resolved, "The socket entrance opening must be larger than the socket corner diameter.", "socket_entrance_chamfer_diameter")
        if entrance_diameter >= plateau_diameter_mm:
            raise _inconsistent(resolved, "The socket entrance opening would break through the top plateau rim.", "socket_entrance_chamfer_diameter")

    minimum_wall = _minimum_remaining_wall(
        head_radius_mm=head_radius,
        head_height_mm=head_height_mm,
        rim_mm=rim_mm,
        plateau_radius_mm=plateau_radius,
        socket_corner_radius_mm=corner_radius,
        socket_bottom_mm=socket_bottom,
        entrance_radius_mm=(entrance_diameter / 2.0 if entrance_diameter is not None else None),
        entrance_depth_mm=entrance_depth,
        collar_radius_mm=collar_radius,
        collar_thickness_mm=(flange_thickness_mm or 0.0),
    )
    if minimum_wall <= MIN_WALL_EPSILON_MM:
        raise _inconsistent(
            resolved,
            "The socket/crown would leave no positive remaining wall at some axial position.",
            "head_top_plateau_diameter",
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
        limit = 2.0 * (collar_radius if collar_radius is not None else head_radius)
        if transition_outer_mm > limit:
            raise _inconsistent(resolved, "The under-head transition exceeds the head envelope.", "transition_radius")
        if envelope_mm is not None:
            base = max(diameter_mm, shank_diameter_mm or diameter_mm)
            if not (base <= envelope_mm <= limit) or transition_outer_mm > envelope_mm:
                raise _inconsistent(resolved, "The transition envelope is inconsistent with the transition or head region.", "transition_envelope_diameter")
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
            radial_envelope_mm=(collar_radius if collar_radius is not None else head_radius),
            visual_plan=visual_plan,
        ).val()
        head = _button_profile(
            head_radius_mm=head_radius,
            head_height_mm=head_height_mm,
            rim_mm=rim_mm,
            plateau_radius_mm=plateau_radius,
            collar_radius_mm=collar_radius,
            collar_thickness_mm=(flange_thickness_mm or 0.0),
        ).val()
        profile_types = sorted(face.geomType() for face in head.Faces())
        profile_face_count = len(head.Faces())
        expected_types = (
            ["CYLINDER", "CYLINDER", "PLANE", "PLANE", "PLANE", "REVOLUTION"]
            if flanged
            else ["CYLINDER", "PLANE", "PLANE", "REVOLUTION"]
        )
        expected_count = 6 if flanged else 4
        if profile_face_count != expected_count or profile_types != expected_types:
            raise InvalidGeometry(
                "The button-head profile is not the expected continuous revolution.",
                dataset_id=resolved.standard.dataset_id,
                details={"profile_face_count": profile_face_count, "profile_surface_types": profile_types},
            )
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
            "The CAD kernel failed while constructing the rounded button-head fastener.",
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
        ("xlen", box.xlen, flange_diameter_mm if flanged and flange_diameter_mm is not None else head_diameter_mm),
        ("ylen", box.ylen, flange_diameter_mm if flanged and flange_diameter_mm is not None else head_diameter_mm),
    ):
        if abs(actual - expected) > GEOMETRY_CHECK_TOLERANCE_MM:
            raise InvalidGeometry(
                f"Generated bounding box check {name!r} failed.",
                dataset_id=resolved.standard.dataset_id,
                details={"actual": actual, "expected": expected},
            )

    metadata = {
        "generator": "button_head_fastener",
        "units": "mm",
        "coordinate_system": dict(COORDINATE_SYSTEM),
        "head_geometry": "flanged_button" if flanged else "button",
        "head_profile": (
            "flat_collar_plus_cylindrical_rim_plus_exact_quarter_ellipse_crown_plus_flat_plateau"
            if flanged
            else "cylindrical_rim_plus_exact_quarter_ellipse_crown_plus_flat_plateau"
        ),
        "head_profile_derivation": "exact ellipse arc with semi-axes (head_radius - plateau_radius, head_height - flange_thickness - button_rim_height)" if flanged else "exact ellipse arc with semi-axes (head_radius - plateau_radius, head_height - button_rim_height)",
        "socket_orientation_deg": SOCKET_VERTEX_START_DEG,
        "socket_bottom_policy": "planar_synthetic_approximation",
        "thread_representation": options.thread_representation.value,
        "requested_thread_representation": options.thread_representation.value,
        "actual_thread_representation": options.thread_representation.value,
        "thread_envelope": "nominal_major_diameter" if visual_plan is None else "nominal_major_diameter_with_annular_visual_grooves",
        "non_helical": True,
        "functional_thread": False,
        "thread_coverage": resolved.thread.coverage,
        "threaded_length_mm": threaded_length_mm,
        "unthreaded_length_mm": max(0.0, length_mm - threaded_length_mm),
        "unthreaded_diameter_mm": shank_diameter_mm if partial else None,
        "nominal_major_diameter_mm": diameter_mm,
        "pitch_mm": pitch_mm,
        "length_mm": length_mm,
        "head_diameter_mm": head_diameter_mm,
        "head_height_mm": head_height_mm,
        "flange_diameter_mm": flange_diameter_mm,
        "flange_thickness_mm": flange_thickness_mm,
        "crown_start_z_mm": crown_start,
        "flange_is_integral": flanged,
        "flange_upper_surface": "planar_annulus" if flanged else None,
        "button_rim_height_mm": rim_mm,
        "head_top_plateau_diameter_mm": plateau_diameter_mm,
        "head_top_plateau_radius_mm": plateau_radius,
        "bearing_region_radius_mm": (flange_diameter_mm / 2.0) if flanged and flange_diameter_mm is not None else head_radius,
        "socket_width_across_flats_mm": socket_waf_mm,
        "socket_width_across_corners_mm": corner_diameter,
        "socket_depth_mm": socket_depth_mm,
        "socket_bottom_z_mm": socket_bottom,
        "socket_extends_into_collar": bool(flanged and flange_thickness_mm is not None and socket_bottom < flange_thickness_mm),
        "socket_remaining_wall_mm": head_radius - corner_radius,
        "minimum_remaining_wall_mm": minimum_wall,
        "socket_remaining_material_below_mm": socket_bottom,
        "socket_entrance_chamfer_diameter_mm": entrance_diameter,
        "socket_entrance_chamfer_depth_mm": entrance_depth,
        "socket_entrance_cone_base_radius_mm": (
            socket_waf_mm / 2.0 - SOCKET_ENTRANCE_CONE_INSET_MM
            if entrance_diameter is not None and entrance_depth is not None
            else None
        ),
        "socket_entrance_cone_policy": "terminates_inside_inscribed_radius",
        "transition_radius_mm": transition_radius_mm,
        "transition_outer_diameter_mm": transition_outer_mm,
        "transition_envelope_diameter_mm": envelope_mm,
        "end_chamfer_length_mm": end_length_mm,
        "end_chamfer_angle_deg": end_angle_deg,
        "tip_diameter_mm": tip_diameter_mm,
        "fundamental_height_mm": metric_thread_dimensions(diameter_mm, pitch_mm).fundamental_height_mm,
        "basic_pitch_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).basic_pitch_diameter_mm,
        "internal_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).internal_minor_diameter_mm,
        "external_basic_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).external_basic_minor_diameter_mm,
        "external_design_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).external_design_minor_diameter_mm,
        "visual_profile_policy": "basic_external_flat_root_60deg" if visual_plan is not None else None,
        "visual_groove_count": visual_plan.groove_count if visual_plan is not None else None,
        "visual_groove_pitch_mm": pitch_mm if visual_plan is not None else None,
        "visual_crest_diameter_mm": diameter_mm if visual_plan is not None else None,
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
        "crown_surface_types": sorted({face.geomType() for face in shape.Faces() if face.geomType() == "REVOLUTION"}),
        "crown_face_count": sum(1 for face in shape.Faces() if face.geomType() == "REVOLUTION"),
        "crown_tangency": "vertical_at_rim_horizontal_at_plateau",
        "head_profile_face_count_before_boolean": profile_face_count,
        "head_profile_surface_types_before_boolean": profile_types,
        "notes": [
            "Synthetic rounded button-head geometry; not ISO 7380-1 or ISO 7380-2 data.",
            "The socket bottom is a planar approximation; no drilling cone or broaching detail is modelled.",
            "External thread representations are non-helical envelopes or visual annular grooves.",
        ],
    }
    return ButtonHeadGeometry(solid=shape, metadata=metadata)


__all__ = ["ButtonHeadGeometry", "COORDINATE_SYSTEM", "build_button_head_fastener"]
