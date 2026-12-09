"""Complete synthetic cylindrical-head hex socket screw with helical threads.

The mechanical head and internal hex socket are taken from the accepted simplified
socket-head construction; the external thread reuses the validated helical generator.
This is an isolated research entry point, not an application representation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cadquery as cq

from ...domain.classification import ComponentCategory, DriveType, HeadGeometry, ThreadCoverage
from ...domain.resolved import ResolvedFastener
from ..errors import InvalidGeometry, UnsupportedComponentGeometry
from ..hex_head import _angle_dimension, _length_dimension
from ..options import GeometryOptions, ThreadRepresentation
from ..button_head import build_button_head_fastener
from ..socket_head import build_socket_head_fastener
from .complete_bolt import _chamfer_body, _make_connector
from .construction import build_helical_thread
from .errors import HelicalConstructionError
from .parameters import ConstructionStrategy, HelicalThreadParameters


@dataclass(frozen=True, slots=True)
class DetailedSocketScrew:
    solid: Any
    metadata: dict[str, Any]


def _require(resolved: ResolvedFastener) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "The socket-screw integration supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head not in {
        HeadGeometry.CYLINDRICAL.value,
        HeadGeometry.BUTTON.value,
        HeadGeometry.FLANGED_BUTTON.value,
    }:
        raise UnsupportedComponentGeometry(
            "The socket-screw integration supports cylindrical, standard button and flanged button heads only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.drive != DriveType.INTERNAL_HEX.value:
        raise UnsupportedComponentGeometry(
            "M2.3.4.1 supports the internal hexagonal socket only.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.coverage != ThreadCoverage.FULL.value:
        raise UnsupportedComponentGeometry(
            "M2.3.4.1 supports full thread coverage only.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length is None or resolved.length.reference != "from_bearing_face":
        raise UnsupportedComponentGeometry(
            "The socket integration requires length from the bearing face.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )


def build_detailed_socket_screw(
    resolved: ResolvedFastener,
    *,
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D,
) -> DetailedSocketScrew:
    """Build one complete cylindrical-head socket screw with genuine full threads."""
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None
    if strategy is not ConstructionStrategy.REFINED_D:
        raise UnsupportedComponentGeometry(
            "The initial socket reference is validated for refined-D only.",
            field="strategy",
            dataset_id=resolved.standard.dataset_id,
        )

    diameter = resolved.thread.diameter_um / 1000.0
    pitch = resolved.thread.pitch_um / 1000.0
    length = resolved.length.nominal_um / 1000.0
    shank_diameter = _length_dimension(resolved, "shank_diameter", required=False) or diameter
    head_diameter = _length_dimension(resolved, "head_diameter")
    head_height = _length_dimension(resolved, "head_height")
    socket_waf = _length_dimension(resolved, "drive_recess_across_flats")
    socket_depth = _length_dimension(resolved, "drive_recess_depth")
    transition_radius = _length_dimension(resolved, "transition_radius", required=False)
    end_chamfer_length = _length_dimension(resolved, "end_chamfer_length", required=False)
    end_chamfer_angle = _angle_dimension(resolved, "end_chamfer_angle_deg")
    if shank_diameter is None or head_diameter is None or head_height is None:
        raise UnsupportedComponentGeometry(
            "Socket mechanical dimensions are incomplete.",
            field="head_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if socket_waf is None or socket_depth is None:
        raise UnsupportedComponentGeometry(
            "Socket width across flats and depth are required.",
            field="drive_recess_across_flats",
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
    flange_diameter = _length_dimension(resolved, "flange_diameter", required=False)
    flange_thickness = _length_dimension(resolved, "flange_thickness", required=False)
    if resolved.variant.head == HeadGeometry.FLANGED_BUTTON.value:
        if flange_diameter is None or flange_thickness is None:
            raise UnsupportedComponentGeometry(
                "The flanged button head requires resolved flange diameter and thickness.",
                field="flange_diameter",
                dataset_id=resolved.standard.dataset_id,
            )
    head_envelope = max(head_diameter, flange_diameter or 0.0)
    if min(diameter, pitch, length, shank_diameter, head_diameter, head_height, socket_waf, socket_depth) <= 0:
        raise InvalidGeometry("Socket, head and thread dimensions must be positive.")
    if abs(resolved.thread.threaded_length_um / 1000.0 - length) > 1e-6:
        raise InvalidGeometry(
            "Full coverage requires the nominal threaded length to equal L.",
            field="thread.threaded_length",
            dataset_id=resolved.standard.dataset_id,
        )
    if end_chamfer_length >= length:
        raise UnsupportedComponentGeometry(
            "The end chamfer must fit inside the nominal threaded length.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )

    # Reuse the accepted simplified head construction, then retain only the head region.
    if resolved.variant.head in {
        HeadGeometry.BUTTON.value,
        HeadGeometry.FLANGED_BUTTON.value,
    }:
        head_source = build_button_head_fastener(
            resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
        )
    else:
        head_source = build_socket_head_fastener(
            resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
        )
    head_box = cq.Solid.makeBox(
        head_envelope + 2.0,
        head_envelope + 2.0,
        head_height + 1.0,
        cq.Vector(-(head_envelope + 2.0) / 2.0, -(head_envelope + 2.0) / 2.0, 0.0),
    )
    head = head_source.solid.intersect(head_box)
    if head is None or not head.isValid() or len(head.Solids()) != 1:
        raise InvalidGeometry(
            "The accepted socket-head region could not be isolated.",
            dataset_id=resolved.standard.dataset_id,
        )

    connector = _make_connector(
        body_radius=shank_diameter / 2.0,
        root_radius=shank_diameter / 2.0 - 17.0 * math.sqrt(3.0) * pitch / 48.0,
        bearing_radius=shank_diameter / 2.0 + transition_radius,
        bearing_height=0.0,
        transition_radius=transition_radius,
    )

    try:
        helical = build_helical_thread(
            HelicalThreadParameters(diameter, pitch, length, strategy=strategy)
        )
        body, discarded = _chamfer_body(
            helical.solid,
            body_radius=diameter / 2.0,
            length=length,
            chamfer_length=end_chamfer_length,
            chamfer_angle_deg=end_chamfer_angle,
        )
        intentional_chamfer_removal = helical.diagnostics.volume_mm3 - body.Volume()
        combined = body.fuse(connector.val(), head)
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise InvalidGeometry(
            "The complete Detailed socket screw construction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = combined.Solids()
    if len(solids) != 1 or not combined.isValid():
        raise InvalidGeometry(
            "The Detailed socket screw must be exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(combined.isValid())},
        )
    box = combined.BoundingBox()
    if abs(box.zmin + length) > 2e-3 or abs(box.zmax - head_height) > 2e-3:
        raise InvalidGeometry(
            "The Detailed socket screw axial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    if abs(box.xlen - head_envelope) > 2e-3 or abs(box.ylen - head_envelope) > 2e-3:
        raise InvalidGeometry(
            "The Detailed socket screw head envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"xlen": box.xlen, "ylen": box.ylen},
        )

    metadata = {
        "generator": "detailed_socket_screw",
        "head_form": resolved.variant.head,
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "standard": resolved.standard.designation,
        "diameter_mm": diameter,
        "shank_diameter_mm": shank_diameter,
        "pitch_mm": pitch,
        "length_mm": length,
        "overall_length_mm": head_height + length,
        "thread_coverage": resolved.thread.coverage,
        "threaded_length_mm": resolved.thread.threaded_length_um / 1000.0,
        "head_diameter_mm": head_diameter,
        "head_height_mm": head_height,
        "button_rim_height_mm": (
            resolved.dimensions["button_rim_height"].value_um / 1000.0
            if "button_rim_height" in resolved.dimensions
            and resolved.dimensions["button_rim_height"].value_um is not None
            else None
        ),
        "flange_diameter_mm": flange_diameter,
        "flange_thickness_mm": flange_thickness,
        "head_top_plateau_diameter_mm": (
            resolved.dimensions["head_top_plateau_diameter"].value_um / 1000.0
            if "head_top_plateau_diameter" in resolved.dimensions
            and resolved.dimensions["head_top_plateau_diameter"].value_um is not None
            else None
        ),
        "socket_width_across_flats_mm": socket_waf,
        "socket_depth_mm": socket_depth,
        "socket_bottom_z_mm": head_height - socket_depth,
        "socket_remaining_material_below_mm": head_height - socket_depth,
        "bearing_plane_z": 0.0,
        "head_region_z": [0.0, head_height],
        "transition_region_z": [-transition_radius, 0.0],
        "helical_nominal_region_z": [-length, 0.0],
        "end_chamfer_region_z": [-length, -length + end_chamfer_length],
        "end_chamfer_length_mm": end_chamfer_length,
        "end_chamfer_angle_deg": end_chamfer_angle,
        "strategy": strategy.value,
        "algorithm_revision": helical.diagnostics.algorithm_revision,
        "phase_convention": "canonical_root_at_construction_origin",
        "construction_adjustment_mm": helical.diagnostics.construction.root_overlap_mm,
        "helical_volume_mm3": helical.diagnostics.volume_mm3,
        "complete_volume_mm3": float(combined.Volume()),
        "region_policy": "geometric transition/termination only; not a manufacturing runout claim",
        "end_chamfer_intentional_removal_mm3": intentional_chamfer_removal,
        "end_chamfer_rejected_fragment_mm3": discarded,
    }
    return DetailedSocketScrew(solid=combined, metadata=metadata)


__all__ = ["DetailedSocketScrew", "build_detailed_socket_screw"]
