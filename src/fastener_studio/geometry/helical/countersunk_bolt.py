"""Complete synthetic countersunk internal-hex screw with helical threads.

Countersunk coordinates differ from ordinary headed screws: the top mounting plane is
Z=0, the head occupies negative Z, and the nominal length includes the head. The isolated
helical body therefore spans only the actual body interval below the conical head.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cadquery as cq

from ...domain.classification import ComponentCategory, DriveType, HeadGeometry, ThreadCoverage
from ...domain.resolved import ResolvedFastener
from ..countersunk_head import build_countersunk_fastener
from ..errors import InvalidGeometry, UnsupportedComponentGeometry
from ..hex_head import _angle_dimension, _length_dimension
from ..options import GeometryOptions, ThreadRepresentation
from .complete_bolt import _chamfer_body
from .construction import build_helical_thread
from .errors import HelicalConstructionError
from .parameters import ConstructionStrategy, HelicalThreadParameters


@dataclass(frozen=True, slots=True)
class DetailedCountersunkScrew:
    solid: Any
    metadata: dict[str, Any]


def _require(resolved: ResolvedFastener) -> None:
    if resolved.category is not ComponentCategory.HEADED_FASTENER:
        raise UnsupportedComponentGeometry(
            "The countersunk integration supports headed fasteners only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.head != HeadGeometry.COUNTERSUNK.value:
        raise UnsupportedComponentGeometry(
            "The countersunk integration supports countersunk heads only.",
            field="variant.head",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.drive not in {
        DriveType.SLOTTED.value,
        DriveType.PHILLIPS.value,
        DriveType.POZIDRIV.value,
        DriveType.INTERNAL_HEX.value,
        DriveType.HEXALOBULAR.value,
    }:
        raise UnsupportedComponentGeometry(
            "The countersunk integration supports slotted, Phillips-style, Pozidriv-style, internal-hex and hexalobular drives.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.coverage != ThreadCoverage.FULL.value:
        raise UnsupportedComponentGeometry(
            "The initial countersunk reference supports full coverage only.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length is None or resolved.length.reference != "including_head":
        raise UnsupportedComponentGeometry(
            "Countersunk length must include the head.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )


def build_detailed_countersunk_screw(
    resolved: ResolvedFastener,
    *,
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D,
) -> DetailedCountersunkScrew:
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None
    if strategy is not ConstructionStrategy.REFINED_D:
        raise UnsupportedComponentGeometry(
            "The initial countersunk reference is validated for refined-D only.",
            field="strategy",
            dataset_id=resolved.standard.dataset_id,
        )

    diameter = resolved.thread.diameter_um / 1000.0
    pitch = resolved.thread.pitch_um / 1000.0
    overall = resolved.length.nominal_um / 1000.0
    head_diameter = _length_dimension(resolved, "head_diameter")
    head_height = _length_dimension(resolved, "head_height")
    junction_diameter = _length_dimension(resolved, "head_junction_diameter")
    countersink_angle = _angle_dimension(resolved, "countersink_angle_deg")
    socket_waf = _length_dimension(resolved, "drive_recess_across_flats", required=False)
    socket_depth = _length_dimension(resolved, "drive_recess_depth")
    end_chamfer_length = _length_dimension(resolved, "end_chamfer_length")
    end_chamfer_angle = _angle_dimension(resolved, "end_chamfer_angle_deg")
    if None in {
        head_diameter,
        head_height,
        junction_diameter,
        countersink_angle,
        socket_depth,
        end_chamfer_length,
        end_chamfer_angle,
    }:
        raise UnsupportedComponentGeometry(
            "Countersunk head, socket or chamfer dimensions are incomplete.",
            field="head_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    assert head_diameter is not None and head_height is not None
    assert junction_diameter is not None and countersink_angle is not None
    assert socket_depth is not None
    assert end_chamfer_length is not None and end_chamfer_angle is not None
    if overall <= head_height or head_diameter <= junction_diameter:
        raise InvalidGeometry("Countersunk overall/head dimensions are invalid.")
    body_length = overall - head_height
    slot_length = (
        _length_dimension(resolved, "drive_slot_length", required=False)
        if resolved.variant.drive == DriveType.SLOTTED.value
        else None
    )
    if end_chamfer_length >= body_length:
        raise UnsupportedComponentGeometry(
            "The countersunk tip chamfer must fit inside the body length.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )

    # Exact accepted countersunk head/recess from the Simplified mechanical model.
    head_source = build_countersunk_fastener(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    )
    lateral_extent = max(head_diameter, slot_length or 0.0)
    head_box = cq.Solid.makeBox(
        lateral_extent + 2.0,
        head_diameter + 2.0,
        head_height + 1.0,
        cq.Vector(-(lateral_extent + 2.0) / 2.0, -(head_diameter + 2.0) / 2.0, -head_height),
    )
    head = head_source.solid.intersect(head_box)
    if head is None or not head.isValid() or len(head.Solids()) != 1:
        raise InvalidGeometry(
            "The accepted countersunk head region could not be isolated.",
            dataset_id=resolved.standard.dataset_id,
        )

    try:
        helical = build_helical_thread(
            HelicalThreadParameters(diameter, pitch, body_length, strategy=strategy)
        )
        body, discarded = _chamfer_body(
            helical.solid,
            body_radius=diameter / 2.0,
            length=body_length,
            chamfer_length=end_chamfer_length,
            chamfer_angle_deg=end_chamfer_angle,
        )
        body = body.translate(cq.Vector(0, 0, -head_height))
        combined = head.fuse(body)
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise InvalidGeometry(
            "The complete Detailed countersunk construction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = combined.Solids()
    if len(solids) != 1 or not combined.isValid():
        raise InvalidGeometry(
            "The Detailed countersunk screw must be exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(combined.isValid())},
        )
    box = combined.BoundingBox()
    if abs(box.zmin + overall) > 2e-3 or abs(box.zmax) > 2e-3:
        raise InvalidGeometry(
            "The countersunk axial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    if resolved.variant.drive == DriveType.SLOTTED.value:
        envelope_ok = (
            0.0 < box.xlen <= head_diameter + 2e-3
            and abs(box.ylen - head_diameter) <= 2e-3
        )
    else:
        envelope_ok = (
            abs(box.xlen - head_diameter) <= 2e-3
            and abs(box.ylen - head_diameter) <= 2e-3
        )
    if not envelope_ok:
        raise InvalidGeometry(
            "The countersunk head envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"xlen": box.xlen, "ylen": box.ylen, "expected_max": head_diameter},
        )

    metadata = {
        "generator": "detailed_countersunk_screw",
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "standard": resolved.standard.designation,
        "head_form": "countersunk",
        "drive_form": resolved.variant.drive,
        "diameter_mm": diameter,
        "pitch_mm": pitch,
        "overall_length_mm": overall,
        "nominal_body_length_mm": body_length,
        "length_convention": "including_head",
        "head_diameter_mm": head_diameter,
        "head_height_mm": head_height,
        "head_junction_diameter_mm": junction_diameter,
        "countersink_angle_deg": countersink_angle,
        "head_region_z": [-head_height, 0.0],
        "head_body_junction_z": -head_height,
        "helical_construction_interval_z": [-overall, -head_height],
        "helical_construction_length_mm": body_length,
        "thread_coverage": resolved.thread.coverage,
        "drive_recess_depth_mm": socket_depth,
        "drive_slot_length_mm": slot_length,
        "socket_width_across_flats_mm": socket_waf,
        "socket_depth_mm": socket_depth,
        "socket_bottom_z_mm": -socket_depth,
        "socket_remaining_material_below_mm": head_height - socket_depth,
        "top_reference_plane_z": 0.0,
        "tip_z": -overall,
        "end_chamfer_region_z": [-overall, -overall + end_chamfer_length],
        "end_chamfer_length_mm": end_chamfer_length,
        "end_chamfer_angle_deg": end_chamfer_angle,
        "strategy": strategy.value,
        "algorithm_revision": helical.diagnostics.algorithm_revision,
        "phase_convention": "canonical_root_at_construction_origin",
        "construction_adjustment_mm": helical.diagnostics.construction.root_overlap_mm,
        "helical_volume_mm3": helical.diagnostics.volume_mm3,
        "complete_volume_mm3": float(combined.Volume()),
        "region_policy": "geometric body-only thread interval; not a manufacturing runout claim",
        "end_chamfer_intentional_removal_mm3": helical.diagnostics.volume_mm3 - body.Volume(),
        "end_chamfer_rejected_fragment_mm3": discarded,
    }
    return DetailedCountersunkScrew(solid=combined, metadata=metadata)


__all__ = ["DetailedCountersunkScrew", "build_detailed_countersunk_screw"]
