"""Complete synthetic internal-hex flat-point set screw with helical threads."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cadquery as cq

from ...domain.classification import ComponentCategory, DriveType, PointGeometry, ThreadCoverage
from ...domain.resolved import ResolvedFastener
from ..errors import InvalidGeometry, UnsupportedComponentGeometry
from ..hex_head import _angle_dimension, _length_dimension
from ..options import GeometryOptions, ThreadRepresentation
from ..external_body import revolve_points
from ..set_screw import build_set_screw
from .construction import build_helical_thread
from .errors import HelicalConstructionError
from .parameters import ConstructionStrategy, HelicalThreadParameters


@dataclass(frozen=True, slots=True)
class DetailedSetScrew:
    solid: Any
    metadata: dict[str, Any]


def _require(resolved: ResolvedFastener) -> None:
    if resolved.category is not ComponentCategory.SET_SCREW:
        raise UnsupportedComponentGeometry(
            "The set-screw integration supports set screws only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.point not in {
        PointGeometry.FLAT.value,
        PointGeometry.CONE.value,
        PointGeometry.DOG.value,
        PointGeometry.CUP.value,
    }:
        raise UnsupportedComponentGeometry(
            "M2.3.6.2 supports flat, cone, dog and cup points.",
            field="variant.point",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.drive not in {
        DriveType.INTERNAL_HEX.value,
        DriveType.SLOTTED.value,
    }:
        raise UnsupportedComponentGeometry(
            "M2.3.6.2 supports internal-hex and slotted drives.",
            field="variant.drive",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.thread is None or resolved.thread.coverage != ThreadCoverage.FULL.value:
        raise UnsupportedComponentGeometry(
            "M2.3.6.1 supports full thread coverage only.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.length is None or resolved.length.reference != "including_head":
        raise UnsupportedComponentGeometry(
            "Set-screw nominal length includes the point.",
            field="length.reference",
            dataset_id=resolved.standard.dataset_id,
        )


def build_detailed_set_screw(
    resolved: ResolvedFastener,
    *,
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D,
) -> DetailedSetScrew:
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None
    if strategy is not ConstructionStrategy.REFINED_D:
        raise UnsupportedComponentGeometry(
            "The initial set-screw reference is validated for refined-D only.",
            field="strategy",
            dataset_id=resolved.standard.dataset_id,
        )

    diameter = resolved.thread.diameter_um / 1000.0
    pitch = resolved.thread.pitch_um / 1000.0
    length = resolved.length.nominal_um / 1000.0
    radius = diameter / 2.0
    drive = resolved.variant.drive
    point = resolved.variant.point
    socket_waf = _length_dimension(
        resolved,
        "drive_recess_across_flats",
        required=drive == DriveType.INTERNAL_HEX.value,
    )
    socket_depth = _length_dimension(resolved, "drive_recess_depth")
    slot_width = _length_dimension(
        resolved,
        "drive_recess_width",
        required=drive == DriveType.SLOTTED.value,
    )
    point_diameter = _length_dimension(resolved, "point_diameter")
    point_length = _length_dimension(resolved, "point_length", required=False)
    point_angle = (
        _angle_dimension(resolved, "point_angle_deg")
        if "point_angle_deg" in resolved.dimensions
        else None
    )
    point_base = _length_dimension(resolved, "point_base_diameter", required=False)
    entrance_diameter = _length_dimension(
        resolved, "socket_entrance_chamfer_diameter", required=False
    )
    entrance_depth = _length_dimension(
        resolved, "socket_entrance_chamfer_depth", required=False
    )
    end_chamfer = _length_dimension(resolved, "drive_end_chamfer_length", required=False)
    end_chamfer_angle = (
        _angle_dimension(resolved, "drive_end_chamfer_angle_deg")
        if "drive_end_chamfer_angle_deg" in resolved.dimensions
        else None
    )
    if socket_depth is None or point_diameter is None:
        raise UnsupportedComponentGeometry(
            "Set-screw drive or point dimensions are incomplete.",
            field="drive_recess_depth",
            dataset_id=resolved.standard.dataset_id,
        )
    if drive == DriveType.INTERNAL_HEX.value and socket_waf is None:
        raise UnsupportedComponentGeometry(
            "Internal-hex set screws require a socket width across flats.",
            field="drive_recess_across_flats",
            dataset_id=resolved.standard.dataset_id,
        )
    if drive == DriveType.SLOTTED.value and slot_width is None:
        raise UnsupportedComponentGeometry(
            "Slotted set screws require a slot width.",
            field="drive_recess_width",
            dataset_id=resolved.standard.dataset_id,
        )
    point_radius = point_diameter / 2.0
    if point == PointGeometry.CONE.value:
        if point_angle is None or point_base is None or point_angle <= 0.0:
            raise UnsupportedComponentGeometry(
                "Cone-point dimensions are incomplete.",
                field="point_angle_deg",
                dataset_id=resolved.standard.dataset_id,
            )
        point_extent = (point_base / 2.0 - point_radius) / math.tan(
            math.radians(point_angle / 2.0)
        )
    elif point == PointGeometry.DOG.value:
        if point_length is None or point_length <= 0.0:
            raise UnsupportedComponentGeometry(
                "Dog-point length is required.",
                field="point_length",
                dataset_id=resolved.standard.dataset_id,
            )
        point_extent = point_length
    elif point == PointGeometry.CUP.value:
        if point_angle is None or point_base is None:
            raise UnsupportedComponentGeometry(
                "Cup-point external transition dimensions are required.",
                field="point_angle_deg",
                dataset_id=resolved.standard.dataset_id,
            )
        point_extent = (point_base / 2.0 - point_radius) / math.tan(
            math.radians(point_angle / 2.0)
        )
    else:
        point_extent = max(0.1, radius - point_radius)
    point_start = -length + point_extent
    chamfer_length = end_chamfer or 0.0
    if chamfer_length < 0.0 or chamfer_length >= socket_depth:
        raise UnsupportedComponentGeometry(
            "The drive-end chamfer must fit above the socket bottom.",
            field="drive_end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )
    helical_length = length - point_extent - chamfer_length
    if helical_length <= 0.0 or socket_depth >= length - point_extent:
        raise UnsupportedComponentGeometry(
            "Socket and point leave no positive helical interval.",
            field="drive_recess_depth",
            dataset_id=resolved.standard.dataset_id,
        )

    # Exact accepted mechanical reference, preserving point, chamfer and socket.
    mechanical = build_set_screw(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    ).solid

    # Full-length helix for flat/cone/cup points lets the mechanical terminal envelope
    # truncate the grooves naturally. Dog points are functional unthreaded cylinders, so
    # their groove tool starts at the accepted dog shoulder and leaves the dog and its
    # intentional shoulder untouched. Slotted drives keep their existing perimeter slot.
    tool_start = point_start if point == PointGeometry.DOG.value else -length
    tool_length = -tool_start
    try:
        helical = build_helical_thread(
            HelicalThreadParameters(diameter, pitch, tool_length, strategy=strategy)
        )
        cylinder = cq.Solid.makeCylinder(
            radius, tool_length, cq.Vector(0, 0, tool_start), cq.Vector(0, 0, 1)
        )
        groove_tool = cylinder.cut(helical.solid)
        combined = mechanical.cut(groove_tool)
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise InvalidGeometry(
            "The complete Detailed set-screw construction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    solids = combined.Solids()
    if len(solids) != 1 or not combined.isValid():
        raise InvalidGeometry(
            "The Detailed set screw must be exactly one valid solid.",
            dataset_id=resolved.standard.dataset_id,
            details={"solid_count": len(solids), "valid": bool(combined.isValid())},
        )
    box = combined.BoundingBox()
    if abs(box.zmin + length) > 2e-3 or abs(box.zmax) > 2e-3:
        raise InvalidGeometry(
            "The set-screw axial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    expected_x = diameter
    if abs(box.xlen - expected_x) > 2e-3 or abs(box.ylen - diameter) > 2e-3:
        raise InvalidGeometry(
            "The set-screw radial envelope is incorrect.",
            dataset_id=resolved.standard.dataset_id,
            details={"xlen": box.xlen, "ylen": box.ylen, "expected_x": expected_x},
        )

    metadata = {
        "generator": "detailed_set_screw",
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "standard": resolved.standard.designation,
        "family": "set_screw",
        "point_form": point,
        "drive_form": drive,
        "diameter_mm": diameter,
        "pitch_mm": pitch,
        "overall_length_mm": length,
        "length_convention": "including_point",
        "drive_end_plane_z": 0.0,
        "working_face_z": -length,
        "point_diameter_mm": point_diameter,
        "point_axial_extent_mm": point_extent,
        "point_start_z": point_start,
        "drive_end_chamfer_length_mm": chamfer_length,
        "drive_end_chamfer_angle_deg": end_chamfer_angle,
        "helical_construction_interval_z": [tool_start, 0.0],
        "nominal_thread_interval_z": [-length + point_extent, -chamfer_length],
        "helical_construction_length_mm": helical_length,
        "socket_width_across_flats_mm": socket_waf,
        "slot_width_mm": slot_width,
        "drive_recess_depth_mm": socket_depth,
        "socket_depth_mm": socket_depth,
        "socket_bottom_z_mm": -socket_depth,
        "socket_entrance_diameter_mm": entrance_diameter,
        "socket_entrance_depth_mm": entrance_depth,
        "point_length_mm": point_length,
        "point_angle_deg": point_angle,
        "point_base_diameter_mm": point_base,
        "dog_point_excluded_from_groove_tool": point == PointGeometry.DOG.value,
        "thread_coverage": resolved.thread.coverage,
        "strategy": strategy.value,
        "algorithm_revision": helical.diagnostics.algorithm_revision,
        "phase_convention": "canonical_root_at_construction_origin",
        "construction_adjustment_mm": helical.diagnostics.construction.root_overlap_mm,
        "helical_volume_mm3": helical.diagnostics.volume_mm3,
        "complete_volume_mm3": float(combined.Volume()),
        "region_policy": "full-length helix truncated by terminal envelopes; dog point excluded as a functional cylinder; not a runout claim",
        "groove_tool_interval_z": [tool_start, 0.0],
        "terminal_envelope_truncation": True,
    }
    return DetailedSetScrew(solid=combined, metadata=metadata)


__all__ = ["DetailedSetScrew", "build_detailed_set_screw"]
