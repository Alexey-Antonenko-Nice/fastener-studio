"""Complete synthetic hexagonal-head bolt with genuine external helical threads.

This is an isolated research/reusable integration entry point. It is not wired into
the ordinary application API or the Detailed representation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cadquery as cq

from ...domain.classification import ComponentCategory, DriveType, HeadGeometry, ThreadCoverage
from ...domain.resolved import ResolvedFastener
from ..errors import InvalidGeometry, UnsupportedComponentGeometry
from ..external_body import revolve_segments
from ..hex_head import (
    _angle_dimension,
    _build_upper_solid,
    _hex_prism,
    _ideal_corner_diameter,
    _length_dimension,
)
from .construction import build_helical_thread
from .errors import HelicalConstructionError
from .parameters import ConstructionStrategy, HelicalThreadParameters


@dataclass(frozen=True, slots=True)
class DetailedHexBolt:
    solid: Any
    metadata: dict[str, Any]


def _require(resolved: ResolvedFastener) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "The Detailed reference integration supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head != HeadGeometry.HEX.value:
        raise UnsupportedComponentGeometry(
            "The M2.3.1 reference integration supports the ordinary hex head only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.drive != DriveType.EXTERNAL_HEX.value:
        raise UnsupportedComponentGeometry(
            "The reference integration requires the external-hex drive.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.coverage != ThreadCoverage.FULL.value:
        raise UnsupportedComponentGeometry(
            "M2.3.1 supports full thread coverage only.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length is None or resolved.length.reference != "from_bearing_face":
        raise UnsupportedComponentGeometry(
            "The reference integration requires length from the bearing face.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )


def _make_connector(
    *,
    body_radius: float,
    root_radius: float,
    bearing_radius: float,
    bearing_height: float,
    transition_radius: float,
) -> cq.Workplane:
    """Bearing cylinder and under-head transition with an internal overlap stub."""
    start_z = -transition_radius - 0.1
    start = (0.0, start_z)
    segments: list[tuple] = [
        ("line", (root_radius, start_z)),
        ("line", (body_radius, -transition_radius)),
        (
            "arc",
            (body_radius, -transition_radius),
            (
                body_radius + transition_radius * (1.0 - math.sqrt(0.5)),
                -transition_radius + transition_radius * math.sqrt(0.5),
            ),
            (body_radius + transition_radius, 0.0),
        ),
        ("line", (bearing_radius, 0.0)),
        ("line", (bearing_radius, bearing_height)),
        ("line", (0.0, bearing_height)),
    ]
    return revolve_segments(segments, start)


def _chamfer_body(
    solid: Any,
    *,
    body_radius: float,
    length: float,
    chamfer_length: float,
    chamfer_angle_deg: float,
) -> tuple[Any, float]:
    """Cut the resolved conical end chamfer and drop detached cut slivers."""
    tip_radius = body_radius - chamfer_length * math.tan(math.radians(chamfer_angle_deg))
    if tip_radius <= 0:
        raise InvalidGeometry("The resolved end chamfer removes the entire body diameter.")
    outer = cq.Solid.makeCone(
        tip_radius,
        tip_radius + length * math.tan(math.radians(chamfer_angle_deg)),
        length,
        cq.Vector(0.0, 0.0, -length),
        cq.Vector(0.0, 0.0, 1.0),
    )
    cut = solid.intersect(outer)
    pieces = sorted(cut.Solids(), key=lambda item: item.Volume(), reverse=True)
    if not pieces:
        raise InvalidGeometry("The end-chamfer cut removed all material.")
    return pieces[0], float(sum(piece.Volume() for piece in pieces[1:]))


def build_detailed_hex_head_fastener(resolved: ResolvedFastener) -> DetailedHexBolt:
    """Build one complete ordinary hex-head bolt with genuine refined-D threads."""
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None

    diameter = _length_dimension(resolved, "shank_diameter") or (
        resolved.thread.diameter_um / 1000.0
    )
    pitch = resolved.thread.pitch_um / 1000.0
    length = resolved.length.nominal_um / 1000.0
    across_flats = _length_dimension(resolved, "width_across_flats")
    head_height = _length_dimension(resolved, "head_height")
    bearing_diameter = _length_dimension(resolved, "bearing_face_diameter", required=False)
    bearing_height = _length_dimension(resolved, "bearing_face_height", required=False)
    transition_radius = _length_dimension(resolved, "transition_radius", required=False)
    end_chamfer_length = _length_dimension(resolved, "end_chamfer_length", required=False)
    end_chamfer_angle = _angle_dimension(resolved, "end_chamfer_angle_deg")
    head_chamfer_angle = _angle_dimension(resolved, "head_chamfer_angle_deg")
    if across_flats is None or head_height is None:
        raise InvalidGeometry("The reference head dimensions are incomplete.")
    if bearing_diameter is None or bearing_height is None or transition_radius is None:
        raise UnsupportedComponentGeometry(
            "The reference integration requires a bearing face and under-head transition.",
            field="bearing_face_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if end_chamfer_length is None or end_chamfer_angle is None:
        raise UnsupportedComponentGeometry(
            "The reference integration requires an end chamfer.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )
    if head_chamfer_angle is None:
        raise UnsupportedComponentGeometry(
            "The reference integration requires a head chamfer.",
            field="head_chamfer_angle_deg",
            dataset_id=resolved.standard.dataset_id,
        )

    body_radius = diameter / 2.0
    bearing_radius = bearing_diameter / 2.0
    corner_radius = _ideal_corner_diameter(across_flats) / 2.0
    head_chamfer_depth = (corner_radius - across_flats / 2.0) * math.tan(
        math.radians(head_chamfer_angle)
    )
    head_base = bearing_height

    # Existing head construction, reused exactly: revolved upper head intersect
    # the accepted hexagonal prism. No head dimension is changed.
    upper = _build_upper_solid(
        across_flats_mm=across_flats,
        head_height_mm=head_height,
        bearing_face_height_mm=head_base,
        chamfer_depth_mm=head_chamfer_depth,
    )
    prism = _hex_prism(across_flats, base_z=head_base, top_z=head_height)
    head = upper.intersect(prism)

    connector = _make_connector(
        body_radius=body_radius,
        root_radius=body_radius - 17.0 * math.sqrt(3.0) * pitch / 48.0,
        bearing_radius=bearing_radius,
        bearing_height=bearing_height,
        transition_radius=transition_radius,
    )

    try:
        helical = build_helical_thread(
            HelicalThreadParameters(
                diameter, pitch, length, strategy=ConstructionStrategy.REFINED_D
            )
        )
        body, discarded = _chamfer_body(
            helical.solid,
            body_radius=body_radius,
            length=length,
            chamfer_length=end_chamfer_length,
            chamfer_angle_deg=end_chamfer_angle,
        )
        intentional_chamfer_removal = helical.diagnostics.volume_mm3 - body.Volume()
        combined = body.fuse(connector.val()).fuse(head.val())
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise InvalidGeometry(
            "The complete Detailed hex bolt construction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = combined.Solids()
    if len(solids) != 1 or not combined.isValid():
        raise InvalidGeometry(
            "The Detailed bolt must be exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(combined.isValid())},
        )
    box = combined.BoundingBox()
    if abs(box.zmin + length) > 2e-3 or abs(box.zmax - head_height) > 2e-3:
        raise InvalidGeometry(
            "The Detailed bolt axial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    if abs(box.xlen - across_flats) > 2e-3 or abs(box.ylen - 2.0 * corner_radius) > 2e-3:
        raise InvalidGeometry(
            "The Detailed bolt head envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"xlen": box.xlen, "ylen": box.ylen},
        )

    metadata = {
        "generator": "detailed_hex_head_fastener",
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "standard": resolved.standard.designation,
        "diameter_mm": diameter,
        "pitch_mm": pitch,
        "length_mm": length,
        "overall_length_mm": head_height + length,
        "thread_coverage": resolved.thread.coverage,
        "threaded_length_mm": resolved.thread.threaded_length_um / 1000.0,
        "across_flats_mm": across_flats,
        "head_height_mm": head_height,
        "bearing_face_diameter_mm": bearing_diameter,
        "bearing_face_height_mm": bearing_height,
        "transition_radius_mm": transition_radius,
        "end_chamfer_length_mm": end_chamfer_length,
        "end_chamfer_angle_deg": end_chamfer_angle,
        "head_chamfer_angle_deg": head_chamfer_angle,
        "head_chamfer_depth_mm": head_chamfer_depth,
        "bearing_plane_z": 0.0,
        "head_region_z": [head_base, head_height],
        "bearing_region_z": [0.0, bearing_height],
        "transition_region_z": [-transition_radius, 0.0],
        "thread_start_termination_z": [-transition_radius - 0.1, -transition_radius],
        "connector_overlap_mm": 0.1,
        "helical_nominal_region_z": [-length, 0.0],
        "end_chamfer_region_z": [-length, -length + end_chamfer_length],
        "strategy": ConstructionStrategy.REFINED_D.value,
        "algorithm_revision": helical.diagnostics.algorithm_revision,
        "phase_convention": "canonical_root_at_construction_origin",
        "construction_adjustment_mm": helical.diagnostics.construction.root_overlap_mm,
        "helical_volume_mm3": helical.diagnostics.volume_mm3,
        "complete_volume_mm3": float(combined.Volume()),
        "region_policy": (
            "geometric transition/termination only; not a manufacturing runout claim"
        ),
        "end_chamfer_intentional_removal_mm3": intentional_chamfer_removal,
        "end_chamfer_rejected_fragment_mm3": discarded,
        "underhead_stub_region_z": [-transition_radius - 0.1, -transition_radius],
        "underhead_stub_radius_mm": [
            body_radius - 17.0 * math.sqrt(3.0) * pitch / 48.0,
            body_radius,
        ],
    }
    return DetailedHexBolt(solid=combined, metadata=metadata)


__all__ = ["DetailedHexBolt", "build_detailed_hex_head_fastener"]
