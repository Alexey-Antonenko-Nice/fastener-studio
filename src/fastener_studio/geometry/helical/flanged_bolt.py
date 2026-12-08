"""Complete synthetic smooth flanged hex-head bolt with genuine helical threads.

The flanged entry point shares the validated helical body, chamfer and head helpers
with the ordinary hex-head integration. It remains research-only and is not wired
into the application API or the Detailed representation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cadquery as cq

from ...domain.classification import ComponentCategory, DriveType, HeadGeometry, ThreadCoverage
from ...domain.resolved import ResolvedFastener
from ..errors import InvalidGeometry, UnsupportedComponentGeometry
from ..external_body import revolve_points
from ..hex_head import (
    _angle_dimension,
    _build_upper_solid,
    _hex_prism,
    _ideal_corner_diameter,
    _length_dimension,
)
from .complete_bolt import _chamfer_body, _make_connector
from .construction import build_helical_thread
from .errors import HelicalConstructionError
from .parameters import ConstructionStrategy, HelicalThreadParameters


@dataclass(frozen=True, slots=True)
class DetailedFlangedBolt:
    solid: Any
    metadata: dict[str, Any]


def _require(resolved: ResolvedFastener) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "The flanged integration supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head != HeadGeometry.FLANGED_HEX.value:
        raise UnsupportedComponentGeometry(
            "The M2.3.3 integration supports the smooth flanged hex head only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.drive != DriveType.EXTERNAL_HEX.value:
        raise UnsupportedComponentGeometry(
            "The flanged integration requires the external-hex drive.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.coverage != ThreadCoverage.FULL.value:
        raise UnsupportedComponentGeometry(
            "M2.3.3 supports full thread coverage only.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length is None or resolved.length.reference != "from_bearing_face":
        raise UnsupportedComponentGeometry(
            "The flanged integration requires length from the bearing face.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )


def build_detailed_flanged_hex_head_fastener(
    resolved: ResolvedFastener,
    *,
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D,
) -> DetailedFlangedBolt:
    """Build one complete smooth flanged hex-head bolt with genuine full threads."""
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None
    if strategy is not ConstructionStrategy.REFINED_D:
        raise UnsupportedComponentGeometry(
            "The initial flanged reference is validated for refined-D only.",
            field="strategy",
            dataset_id=resolved.standard.dataset_id,
        )

    thread_diameter = resolved.thread.diameter_um / 1000.0
    pitch = resolved.thread.pitch_um / 1000.0
    length = resolved.length.nominal_um / 1000.0
    shank_diameter = _length_dimension(resolved, "shank_diameter")
    across_flats = _length_dimension(resolved, "width_across_flats")
    head_height = _length_dimension(resolved, "head_height")
    flange_diameter = _length_dimension(resolved, "flange_diameter")
    flange_thickness = _length_dimension(resolved, "flange_thickness")
    flange_angle = _angle_dimension(resolved, "flange_upper_angle_deg", required=True)
    transition_radius = _length_dimension(resolved, "transition_radius", required=False)
    end_chamfer_length = _length_dimension(resolved, "end_chamfer_length", required=False)
    end_chamfer_angle = _angle_dimension(resolved, "end_chamfer_angle_deg")
    head_chamfer_angle = _angle_dimension(resolved, "head_chamfer_angle_deg")

    if shank_diameter is None or across_flats is None or head_height is None:
        raise UnsupportedComponentGeometry(
            "The flanged mechanical dimensions are incomplete.",
            field="head/flange",
            dataset_id=resolved.standard.dataset_id,
        )
    if flange_diameter is None or flange_thickness is None or flange_angle is None:
        raise UnsupportedComponentGeometry(
            "Smooth flange dimensions are required.",
            field="flange_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if transition_radius is None:
        raise UnsupportedComponentGeometry(
            "An under-head transition radius is required.",
            field="transition_radius",
            dataset_id=resolved.standard.dataset_id,
        )
    if end_chamfer_length is None or end_chamfer_angle is None:
        raise UnsupportedComponentGeometry(
            "An end chamfer is required.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )
    if head_chamfer_angle is None:
        raise UnsupportedComponentGeometry(
            "A head chamfer is required.",
            field="head_chamfer_angle_deg",
            dataset_id=resolved.standard.dataset_id,
        )
    if min(thread_diameter, pitch, length, shank_diameter) <= 0:
        raise InvalidGeometry("Thread, shank, pitch and length must be positive.")
    if abs(resolved.thread.threaded_length_um / 1000.0 - length) > 1e-6:
        raise InvalidGeometry(
            "Full coverage requires the nominal threaded length to equal L.",
            field="thread.threaded_length",
            dataset_id=resolved.standard.dataset_id,
        )
    if not (0.0 < flange_thickness < head_height):
        raise InvalidGeometry(
            "Flange thickness must be positive and smaller than total head/flange height.",
            field="flange_thickness",
            dataset_id=resolved.standard.dataset_id,
        )
    if flange_diameter <= _ideal_corner_diameter(across_flats):
        raise InvalidGeometry(
            "The flange must enclose the ideal hexagon corner diameter.",
            field="flange_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if end_chamfer_length >= length:
        raise UnsupportedComponentGeometry(
            "The end chamfer must fit inside the nominal threaded length.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )

    thread_radius = thread_diameter / 2.0
    shank_radius = shank_diameter / 2.0
    flange_radius = flange_diameter / 2.0
    corner_radius = _ideal_corner_diameter(across_flats) / 2.0
    head_chamfer_depth = (corner_radius - across_flats / 2.0) * math.tan(
        math.radians(head_chamfer_angle)
    )
    flange_apex_z = flange_thickness + flange_radius * math.tan(
        math.radians(flange_angle)
    )
    if flange_apex_z > head_height:
        raise InvalidGeometry(
            "The flange cone apex would exceed the total head/flange height.",
            field="flange_upper_angle_deg",
            dataset_id=resolved.standard.dataset_id,
        )

    # Existing hex upper head, with the flange supplying the bearing-side material.
    upper = _build_upper_solid(
        across_flats_mm=across_flats,
        head_height_mm=head_height,
        bearing_face_height_mm=0.0,
        chamfer_depth_mm=head_chamfer_depth,
    )
    prism = _hex_prism(across_flats, base_z=0.0, top_z=head_height)
    hex_head = upper.intersect(prism)
    flange_points = [
        (0.0, 0.0),
        (flange_radius, 0.0),
        (flange_radius, flange_thickness),
        (0.0, flange_apex_z),
    ]
    flange = revolve_points(flange_points)
    head_flange = hex_head.union(flange).val()

    # The existing lower-body transition is reused at the bearing side. It ends
    # at body_radius + transition_radius; the flange disk supplies the bearing face.
    connector = _make_connector(
        body_radius=shank_radius,
        root_radius=thread_radius - 17.0 * math.sqrt(3.0) * pitch / 48.0,
        bearing_radius=shank_radius + transition_radius,
        bearing_height=0.0,
        transition_radius=transition_radius,
    )

    try:
        helical = build_helical_thread(
            HelicalThreadParameters(
                thread_diameter,
                pitch,
                length,
                strategy=strategy,
            )
        )
        body, discarded = _chamfer_body(
            helical.solid,
            body_radius=thread_radius,
            length=length,
            chamfer_length=end_chamfer_length,
            chamfer_angle_deg=end_chamfer_angle,
        )
        intentional_chamfer_removal = helical.diagnostics.volume_mm3 - body.Volume()
        combined = body.fuse(connector.val(), head_flange)
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise InvalidGeometry(
            "The complete flanged Detailed bolt construction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = combined.Solids()
    if len(solids) != 1 or not combined.isValid():
        raise InvalidGeometry(
            "The flanged Detailed bolt must be exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(combined.isValid())},
        )
    box = combined.BoundingBox()
    if abs(box.zmin + length) > 2e-3 or abs(box.zmax - head_height) > 2e-3:
        raise InvalidGeometry(
            "The flanged Detailed bolt axial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    if abs(box.xlen - flange_diameter) > 2e-3 or abs(box.ylen - flange_diameter) > 2e-3:
        raise InvalidGeometry(
            "The flanged Detailed bolt radial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"xlen": box.xlen, "ylen": box.ylen},
        )

    metadata = {
        "generator": "detailed_flanged_hex_head_fastener",
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "standard": resolved.standard.designation,
        "diameter_mm": thread_diameter,
        "shank_diameter_mm": shank_diameter,
        "pitch_mm": pitch,
        "length_mm": length,
        "overall_length_mm": head_height + length,
        "thread_coverage": resolved.thread.coverage,
        "threaded_length_mm": resolved.thread.threaded_length_um / 1000.0,
        "across_flats_mm": across_flats,
        "head_height_mm": head_height,
        "flange_diameter_mm": flange_diameter,
        "flange_thickness_mm": flange_thickness,
        "flange_upper_angle_deg": flange_angle,
        "flange_cone_apex_z_mm": flange_apex_z,
        "hex_height_mm": head_height - flange_thickness,
        "bearing_plane_z": 0.0,
        "head_flange_region_z": [0.0, head_height],
        "transition_region_z": [-transition_radius, 0.0],
        "helical_nominal_region_z": [-length, 0.0],
        "end_chamfer_region_z": [-length, -length + end_chamfer_length],
        "end_chamfer_length_mm": end_chamfer_length,
        "end_chamfer_angle_deg": end_chamfer_angle,
        "head_chamfer_angle_deg": head_chamfer_angle,
        "strategy": strategy.value,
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
    }
    return DetailedFlangedBolt(solid=combined, metadata=metadata)


__all__ = ["DetailedFlangedBolt", "build_detailed_flanged_hex_head_fastener"]
