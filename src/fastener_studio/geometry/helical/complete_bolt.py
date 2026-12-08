"""Complete synthetic hexagonal-head bolt with genuine external helical threads.

This is an isolated research/reusable integration entry point. It is not wired into
the ordinary application API or the Detailed representation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse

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
    if resolved.thread is None or resolved.thread.coverage not in {
        ThreadCoverage.FULL.value,
        ThreadCoverage.PARTIAL.value,
    }:
        raise UnsupportedComponentGeometry(
            "The reference integration supports full or partial thread coverage only.",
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


def _make_smooth_shank(
    *,
    shank_radius: float,
    root_radius: float,
    thread_start_z: float,
    top_z: float,
    overlap: float,
) -> cq.Workplane:
    """Smooth shank with an internal, conical thread-side termination overlap."""
    start = (0.0, thread_start_z - overlap)
    full_start = thread_start_z - 0.001
    outer_radius = shank_radius + 1e-6
    segments: list[tuple] = [
        ("line", (root_radius, thread_start_z - overlap)),
        ("line", (outer_radius, full_start)),
        ("line", (outer_radius, top_z)),
        ("line", (0.0, top_z)),
    ]
    return revolve_segments(segments, start)


def _fuse_fuzzy(a: Any, b: Any, fuzzy: float = 1e-4) -> Any:
    """Fuse shank and thread with a small fuzzy tolerance at the termination."""
    operation = BRepAlgoAPI_Fuse(a.wrapped, b.wrapped)
    operation.SetFuzzyValue(fuzzy)
    operation.Build()
    if not operation.IsDone():
        raise InvalidGeometry("The smooth-shank/thread fuzzy fuse failed.")
    return cq.Solid(operation.Shape())


def build_detailed_hex_head_fastener(
    resolved: ResolvedFastener,
    *,
    strategy: ConstructionStrategy = ConstructionStrategy.REFINED_D,
) -> DetailedHexBolt:
    """Build one complete ordinary hex-head bolt with genuine helical threads.

    Full coverage uses the accepted M2.3.1 path. Partial coverage places the
    threaded body at the tip, adds a resolved-diameter smooth shank, and uses an
    explicit geometric shank/thread termination. No strategy fallback occurs.
    """
    _require(resolved)
    assert resolved.thread is not None and resolved.length is not None
    if strategy not in {ConstructionStrategy.REFINED_D, ConstructionStrategy.E5}:
        raise UnsupportedComponentGeometry(
            "The complete bolt supports explicit refined-D or E5 construction only.",
            field="strategy",
            dataset_id=resolved.standard.dataset_id,
        )

    thread_diameter = resolved.thread.diameter_um / 1000.0
    shank_diameter = _length_dimension(resolved, "shank_diameter")
    pitch = resolved.thread.pitch_um / 1000.0
    length = resolved.length.nominal_um / 1000.0
    if shank_diameter is None:
        raise UnsupportedComponentGeometry(
            "A resolved smooth-shank diameter is required.",
            field="shank_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if min(thread_diameter, shank_diameter, pitch, length) <= 0:
        raise InvalidGeometry("Thread, shank, pitch and length must be positive.")

    coverage = resolved.thread.coverage
    threaded_length = resolved.thread.threaded_length_um / 1000.0
    if coverage == ThreadCoverage.FULL.value:
        if abs(threaded_length - length) > 1e-6:
            raise InvalidGeometry(
                "Full coverage requires the nominal threaded length to equal L.",
                field="thread.threaded_length",
                dataset_id=resolved.standard.dataset_id,
            )
        thread_start = 0.0
    elif coverage == ThreadCoverage.PARTIAL.value:
        if not (0.0 < threaded_length < length):
            raise InvalidGeometry(
                "Partial coverage requires 0 < b < L.",
                field="thread.threaded_length",
                dataset_id=resolved.standard.dataset_id,
            )
        thread_start = -length + threaded_length
    else:
        raise UnsupportedComponentGeometry(
            "Only full or partial coverage is supported.",
            field="thread.coverage",
            dataset_id=resolved.standard.dataset_id,
        )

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
    if end_chamfer_length >= threaded_length:
        raise UnsupportedComponentGeometry(
            "The end chamfer must fit inside the nominal threaded length.",
            field="end_chamfer_length",
            dataset_id=resolved.standard.dataset_id,
        )

    thread_radius = thread_diameter / 2.0
    shank_radius = shank_diameter / 2.0
    bearing_radius = bearing_diameter / 2.0
    corner_radius = _ideal_corner_diameter(across_flats) / 2.0
    head_chamfer_depth = (corner_radius - across_flats / 2.0) * math.tan(
        math.radians(head_chamfer_angle)
    )
    head_base = bearing_height
    thread_root_radius = thread_radius - 17.0 * math.sqrt(3.0) * pitch / 48.0
    connector_root_radius = min(thread_root_radius, shank_radius * 0.98)

    upper = _build_upper_solid(
        across_flats_mm=across_flats,
        head_height_mm=head_height,
        bearing_face_height_mm=head_base,
        chamfer_depth_mm=head_chamfer_depth,
    )
    prism = _hex_prism(across_flats, base_z=head_base, top_z=head_height)
    head = upper.intersect(prism)

    connector = _make_connector(
        body_radius=shank_radius,
        root_radius=connector_root_radius,
        bearing_radius=bearing_radius,
        bearing_height=bearing_height,
        transition_radius=transition_radius,
    )

    try:
        helical = build_helical_thread(
            HelicalThreadParameters(
                thread_diameter,
                pitch,
                threaded_length,
                strategy=strategy,
            )
        )
        body_local, discarded = _chamfer_body(
            helical.solid,
            body_radius=thread_radius,
            length=threaded_length,
            chamfer_length=end_chamfer_length,
            chamfer_angle_deg=end_chamfer_angle,
        )
        intentional_chamfer_removal = helical.diagnostics.volume_mm3 - body_local.Volume()
        body = body_local.translate(cq.Vector(0.0, 0.0, thread_start))

        parts = [body]
        shank_overlap = 0.0
        smooth_shank_length = length - threaded_length
        if coverage == ThreadCoverage.PARTIAL.value:
            shank_overlap = 0.1
            shank = _make_smooth_shank(
                shank_radius=shank_radius,
                root_radius=thread_root_radius,
                thread_start_z=thread_start,
                top_z=0.0,
                overlap=shank_overlap,
            )
            base = _fuse_fuzzy(body, shank.val())
            combined = base.fuse(connector.val(), head.val())
        else:
            parts.extend([connector.val(), head.val()])
            combined = parts[0].fuse(*parts[1:])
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
        "diameter_mm": thread_diameter,
        "shank_diameter_mm": shank_diameter,
        "shank_actual_diameter_mm": (
            2.0 * (shank_radius + 1e-6)
            if coverage == ThreadCoverage.PARTIAL.value
            else shank_diameter
        ),
        "shank_outer_radius_overlap_mm": (
            1e-6 if coverage == ThreadCoverage.PARTIAL.value else 0.0
        ),
        "pitch_mm": pitch,
        "length_mm": length,
        "overall_length_mm": head_height + length,
        "thread_coverage": coverage,
        "threaded_length_mm": threaded_length,
        "smooth_shank_length_mm": smooth_shank_length,
        "thread_start_z": thread_start,
        "tip_z": -length,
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
        "thread_start_termination_z": [thread_start - 0.1, thread_start],
        "connector_overlap_mm": 0.1,
        "shank_thread_interface_z": thread_start,
        "shank_overlap_mm": shank_overlap,
        "helical_nominal_region_z": [-length, thread_start],
        "smooth_shank_region_z": [thread_start, 0.0],
        "end_chamfer_region_z": [-length, -length + end_chamfer_length],
        "strategy": strategy.value,
        "algorithm_revision": helical.diagnostics.algorithm_revision,
        "phase_convention": "canonical_root_at_construction_origin",
        "phase_reference": "thread_start_translation",
        "construction_adjustment_mm": helical.diagnostics.construction.root_overlap_mm,
        "helical_volume_mm3": helical.diagnostics.volume_mm3,
        "complete_volume_mm3": float(combined.Volume()),
        "region_policy": (
            "geometric transition/termination only; not a manufacturing runout claim"
        ),
        "end_chamfer_intentional_removal_mm3": intentional_chamfer_removal,
        "end_chamfer_rejected_fragment_mm3": discarded,
        "underhead_stub_region_z": [-transition_radius - 0.1, -transition_radius],
        "underhead_stub_radius_mm": [connector_root_radius, shank_radius],
    }
    return DetailedHexBolt(solid=combined, metadata=metadata)


__all__ = ["DetailedHexBolt", "build_detailed_hex_head_fastener"]
