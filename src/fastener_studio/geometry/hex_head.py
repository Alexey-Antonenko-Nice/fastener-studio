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
from ..domain.metric_thread import metric_thread_dimensions
from ..domain.resolved import ResolvedFastener
from .external_body import (
    build_external_body,
    revolve_points,
)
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
    if resolved.variant.head not in {HeadGeometry.HEX.value, HeadGeometry.FLANGED_HEX.value}:
        raise UnsupportedComponentGeometry(
            "This generator supports external hexagonal and flanged-hexagonal heads only.",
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
    return revolve_points(points)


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

    flanged = resolved.variant.head == HeadGeometry.FLANGED_HEX.value
    flange_diameter_mm: float | None = None
    flange_thickness_mm: float | None = None
    flange_upper_angle_deg: float | None = None
    if flanged:
        flange_diameter_mm = _length_dimension(resolved, "flange_diameter")
        flange_thickness_mm = _length_dimension(resolved, "flange_thickness")
        flange_upper_angle_deg = _angle_dimension(
            resolved, "flange_upper_angle_deg", required=True
        )
        assert flange_upper_angle_deg is not None
        if not (0.0 <= flange_upper_angle_deg <= 80.0):
            raise _inconsistent(
                resolved,
                "flange_upper_angle_deg must be between 0 and 80 degrees from the horizontal bearing plane.",
                field="flange_upper_angle_deg",
            )
        assert flange_diameter_mm is not None and flange_thickness_mm is not None
        ideal_corner = _ideal_corner_diameter(across_flats)
        if flange_diameter_mm <= ideal_corner:
            raise _inconsistent(
                resolved,
                "The flange diameter must enclose the ideal hexagon corner diameter.",
                field="flange_diameter",
            )
        if not (0 < flange_thickness_mm < head_height):
            raise _inconsistent(
                resolved,
                "Flange thickness must be positive and smaller than overall head height.",
                field="flange_thickness",
            )
        if flange_diameter_mm <= across_flats:
            raise _inconsistent(
                resolved,
                "The flange must be wider than the hexagon across flats.",
                field="flange_diameter",
            )
    else:
        for key in ("flange_diameter", "flange_thickness", "flange_upper_angle_deg"):
            if resolved.dimensions.get(key) is not None:
                raise _inconsistent(
                    resolved,
                    f"{key} is only valid for a flanged_hex head.",
                    field=key,
                )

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
    if flanged and (bearing_diameter_mm is not None or bearing_height_mm is not None):
        raise _inconsistent(
            resolved,
            "A flanged hex head uses flange_diameter/flange_thickness, not a bearing-face feature.",
            field="bearing_face_diameter",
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
            flange_diameter_mm
            if flanged
            else bearing_diameter_mm
            if bearing_diameter_mm is not None
            else across_flats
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
        available = head_height - (
            flange_thickness_mm if flanged else (bearing_height_mm or 0.0)
        )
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
            flange_diameter_mm
            if flanged
            else bearing_diameter_mm
            if bearing_diameter_mm is not None
            else across_flats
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

    flange_cone_apex_z = (
        flange_thickness_mm
        + (flange_diameter_mm / 2.0) * math.tan(math.radians(flange_upper_angle_deg))
        if flanged
        else None
    )
    flange_cone_flat_z = (
        flange_thickness_mm
        + (flange_diameter_mm / 2.0 - across_flats / 2.0)
        * math.tan(math.radians(flange_upper_angle_deg))
        if flanged
        else None
    )
    flange_cone_corner_z = (
        flange_thickness_mm
        + (flange_diameter_mm / 2.0 - _ideal_corner_diameter(across_flats) / 2.0)
        * math.tan(math.radians(flange_upper_angle_deg))
        if flanged
        else None
    )
    if flanged:
        assert flange_cone_apex_z is not None
        assert flange_cone_flat_z is not None
        assert flange_cone_corner_z is not None
        top_limit = head_height - (chamfer_depth_mm or 0.0)
        if flange_cone_apex_z > head_height:
            raise _inconsistent(
                resolved,
                "The flange cone apex would exceed the overall head height.",
                field="flange_upper_angle_deg",
            )
        if flange_cone_flat_z >= top_limit:
            raise _inconsistent(
                resolved,
                "The conical flange leaves insufficient usable hexagonal wrenching height.",
                field="flange_upper_angle_deg",
            )
        if flange_cone_corner_z >= top_limit:
            raise _inconsistent(
                resolved,
                "The conical flange would intersect the head top chamfer.",
                field="flange_upper_angle_deg",
            )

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
        lower = build_external_body(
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
            radial_envelope_mm=(
                flange_diameter_mm / 2.0 if flanged else across_flats / 2.0
            ),
            visual_plan=visual_plan,
        )
        # For a flanged head the revolved flange profile itself supplies the
        # material below the hexagon. The hexagonal head starts at Z=0 so the
        # cone can terminate inside it without an exposed central shoulder.
        head_base_z = 0.0 if flanged else (bearing_height_mm or 0.0)
        upper = _build_upper_solid(
            across_flats_mm=across_flats,
            head_height_mm=head_height,
            bearing_face_height_mm=head_base_z,
            chamfer_depth_mm=chamfer_depth_mm,
        )
        prism = _hex_prism(
            across_flats,
            base_z=head_base_z,
            top_z=head_height,
        )
        upper = upper.intersect(prism)
        combined = lower.union(upper)
        if flanged:
            assert flange_diameter_mm is not None and flange_thickness_mm is not None
            assert flange_upper_angle_deg is not None
            if flange_upper_angle_deg == 0:
                flange_points = [
                    (0.0, 0.0),
                    (flange_diameter_mm / 2.0, 0.0),
                    (flange_diameter_mm / 2.0, flange_thickness_mm),
                    (0.0, flange_thickness_mm),
                ]
            else:
                assert flange_cone_apex_z is not None
                flange_points = [
                    (0.0, 0.0),
                    (flange_diameter_mm / 2.0, 0.0),
                    (flange_diameter_mm / 2.0, flange_thickness_mm),
                    (0.0, flange_cone_apex_z),
                ]
            flange = revolve_points(flange_points)
            combined = combined.union(flange)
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
    head_extent_x = flange_diameter_mm if flanged else across_flats
    head_extent_y = flange_diameter_mm if flanged else ideal_corner
    checks = {
        "zmin": (box.zmin, -length_mm),
        "zmax": (box.zmax, head_height),
        "xlen": (box.xlen, head_extent_x),
        "ylen": (box.ylen, head_extent_y),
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
        "generator": "flanged_hex_head_fastener" if flanged else "hex_head_fastener",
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
        "head_geometry": "flanged_hex" if flanged else "hex",
        "flange_diameter_mm": flange_diameter_mm,
        "flange_thickness_mm": flange_thickness_mm,
        "flange_upper_angle_deg": flange_upper_angle_deg,
        "flange_cone_apex_z_mm": flange_cone_apex_z,
        "flange_cone_flat_intersection_z_mm": flange_cone_flat_z,
        "flange_cone_corner_intersection_z_mm": flange_cone_corner_z,
        "hex_height_mm": head_height - flange_thickness_mm if flanged else None,
        "flange_upper_surface": (
            "conical" if flanged and (flange_upper_angle_deg or 0) > 0
            else "planar_annular_shoulder" if flanged
            else None
        ),
        "flange_transition": (
            "conical_to_hex_intersection" if flanged and (flange_upper_angle_deg or 0) > 0
            else "sharp_hex_to_flange_shoulder" if flanged
            else None
        ),
        "serrations": "not_implemented" if flanged else None,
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
        "fundamental_height_mm": metric_thread_dimensions(diameter_mm, pitch_mm).fundamental_height_mm,
        "basic_pitch_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).basic_pitch_diameter_mm,
        "internal_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).internal_minor_diameter_mm,
        "external_basic_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).external_basic_minor_diameter_mm,
        "external_design_minor_diameter_mm": metric_thread_dimensions(diameter_mm, pitch_mm).external_design_minor_diameter_mm,
        "visual_profile_policy": "basic_external_flat_root_60deg" if visual_plan is not None else None,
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
