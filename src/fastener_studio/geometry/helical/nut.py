"""Isolated Detailed internal-thread integration for normal hexagonal nuts.

The mechanical envelope is the existing Simplified hex-nut solid; the only
additional operation is subtraction of the accepted reusable internal helical
cavity. This module is not wired into public dispatch, the API or the worker.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

from ...domain.classification import ComponentCategory, NutGeometry, ThreadDirection
from ...domain.resolved import ResolvedFastener
from ..errors import (
    CadKernelFailure,
    InconsistentGeometryDimension,
    InvalidGeometry,
    UnsupportedComponentGeometry,
)
from ..hex_nut import HexNutGeometry, build_hex_nut
from .internal_construction import InternalCavityResult, build_internal_cavity
from .internal_parameters import InternalThreadParameters, resolve_internal_profile

_BOX_TOLERANCE_MM = 2e-3
_VOLUME_EPSILON_MM3 = 1e-6
_BORE_TOLERANCE_MM = 1e-5


@dataclass(frozen=True, slots=True)
class DetailedHexNutGeometry:
    """Final Detailed nut plus its Simplified and cavity construction stages."""

    solid: Any
    simplified: HexNutGeometry
    cavity: InternalCavityResult
    metadata: dict[str, Any]


def _require_hex_variant(
    resolved: ResolvedFastener, expected_variant: NutGeometry
) -> None:
    if resolved.category is not ComponentCategory.NUT:
        raise UnsupportedComponentGeometry(
            "Detailed hex nut integration supports nuts only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
        )
    if resolved.variant.nut_geometry != expected_variant.value:
        raise UnsupportedComponentGeometry(
            "Detailed internal-thread integration does not support this nut variant.",
            field="variant.geometry",
            dataset_id=resolved.standard.dataset_id,
            details={
                "geometry": resolved.variant.nut_geometry,
                "expected": expected_variant.value,
            },
        )
    if resolved.thread is None or resolved.thread.direction != ThreadDirection.RIGHT.value:
        raise UnsupportedComponentGeometry(
            "A resolved right-hand internal thread is required.",
            field="thread.direction",
            dataset_id=resolved.standard.dataset_id,
        )


def _inside(shape: Any, x: float, y: float, z: float) -> bool:
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    classifier.Perform(gp_Pnt(x, y, z), 1e-6)
    return classifier.State() == TopAbs_IN


def _validate_envelope(
    detailed: Any,
    simplified: HexNutGeometry,
    height_mm: float,
    expected_x_mm: float,
    expected_y_mm: float,
) -> None:
    box = detailed.BoundingBox()
    checks = (
        ("zmin", box.zmin, 0.0),
        ("zmax", box.zmax, height_mm),
        ("xlen", box.xlen, expected_x_mm),
        ("ylen", box.ylen, expected_y_mm),
    )
    for name, actual, expected in checks:
        if abs(actual - expected) > _BOX_TOLERANCE_MM:
            raise InvalidGeometry(
                f"Detailed nut envelope check {name!r} failed.",
                details={"actual": actual, "expected": expected},
            )
    sbox = simplified.solid.BoundingBox()
    if (
        abs(box.zmin - sbox.zmin) > _BOX_TOLERANCE_MM
        or abs(box.zmax - sbox.zmax) > _BOX_TOLERANCE_MM
        or abs(box.xlen - sbox.xlen) > _BOX_TOLERANCE_MM
        or abs(box.ylen - sbox.ylen) > _BOX_TOLERANCE_MM
    ):
        raise InvalidGeometry("Detailed nut changed the Simplified mechanical envelope.")


def _build_detailed_hex_nut(
    resolved: ResolvedFastener, expected_variant: NutGeometry
) -> DetailedHexNutGeometry:
    """Shared Detailed hex-nut integration for normal and thin variants."""
    _require_hex_variant(resolved, expected_variant)
    assert resolved.thread is not None
    d = resolved.thread.diameter_um / 1000.0
    p = resolved.thread.pitch_um / 1000.0
    simplified = build_hex_nut(resolved)
    metadata = simplified.metadata
    m = float(metadata["nut_height_mm"])
    waf = float(metadata["width_across_flats_mm"])
    corner = float(metadata["ideal_corner_diameter_mm"])
    profile = resolve_internal_profile(InternalThreadParameters(d, p, m, 0.0))
    simplified_bore = metadata.get("simplified_bore_diameter_mm")
    if simplified_bore is None or abs(float(simplified_bore) - profile.internal_minor_diameter_mm) > _BORE_TOLERANCE_MM:
        raise InconsistentGeometryDimension(
            "The existing Simplified bore is incompatible with the intended internal minor diameter.",
            field="simplified_bore_diameter_mm",
            dataset_id=resolved.standard.dataset_id,
            details={
                "simplified_bore_diameter_mm": simplified_bore,
                "internal_minor_diameter_mm": profile.internal_minor_diameter_mm,
            },
        )
    if waf / math.sqrt(3.0) <= profile.major_radius_mm:
        raise InconsistentGeometryDimension(
            "The nut external envelope does not enclose the internal major radius.",
            field="width_across_flats",
            dataset_id=resolved.standard.dataset_id,
        )
    try:
        cavity = build_internal_cavity(InternalThreadParameters(d, p, m, 0.0))
        detailed = simplified.solid.cut(cavity.solid)
    except Exception as exc:
        raise CadKernelFailure(
            "Detailed nut cavity construction or subtraction failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc
    if not detailed.isValid():
        raise InvalidGeometry("Detailed nut is not a valid B-rep.")
    if len(detailed.Solids()) != 1 or len(detailed.Shells()) != 1:
        raise InvalidGeometry(
            "Detailed nut must contain exactly one solid and one closed shell.",
            details={"solids": len(detailed.Solids()), "shells": len(detailed.Shells())},
        )
    volume = float(detailed.Volume())
    if not math.isfinite(volume) or volume <= 0:
        raise InvalidGeometry("Detailed nut volume is not finite and positive.")
    expected_x = float(metadata.get("flange_diameter_mm") or waf)
    expected_y = expected_x if expected_variant is NutGeometry.FLANGED else corner
    _validate_envelope(detailed, simplified, m, expected_x, expected_y)

    # Independent subset/removal accounting. The intersection is evaluated
    # separately from the final subtraction and from the cavity tool.
    try:
        added = detailed.cut(simplified.solid)
        removed = simplified.solid.cut(detailed)
        overlap = simplified.solid.intersect(cavity.solid)
    except Exception as exc:
        raise CadKernelFailure(
            "Detailed nut volume-accounting Boolean failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc
    added_volume = float(added.Volume())
    removed_volume = float(removed.Volume())
    overlap_volume = float(overlap.Volume())
    if added_volume > _VOLUME_EPSILON_MM3:
        raise InvalidGeometry(
            "Detailed nut contains material outside the Simplified nut.",
            details={"added_volume_mm3": added_volume},
        )
    outside_cavity = removed.cut(cavity.solid)
    outside_cavity_volume = float(outside_cavity.Volume())
    if outside_cavity_volume > _VOLUME_EPSILON_MM3:
        raise InvalidGeometry(
            "Detailed nut removed material outside the internal cavity envelope.",
            details={"outside_cavity_volume_mm3": outside_cavity_volume},
        )
    expected = float(simplified.solid.Volume()) - overlap_volume
    accounting_residual = volume - expected
    if abs(accounting_residual) > max(_VOLUME_EPSILON_MM3, 1e-5 * expected):
        raise InvalidGeometry(
            "Detailed nut volume accounting failed.",
            details={"actual": volume, "expected": expected, "residual": accounting_residual},
        )

    for z in (0.05, m / 2.0, m - 0.05):
        if _inside(detailed, 0.0, 0.0, z):
            raise InvalidGeometry("Detailed nut bore is not open on the axis.", details={"z": z})
    mid_radius = (profile.major_radius_mm + profile.minor_radius_mm) / 2.0
    middle = m / 2.0
    occupancy = [
        _inside(
            detailed,
            mid_radius * math.cos(2.0 * math.pi * i / 72.0),
            mid_radius * math.sin(2.0 * math.pi * i / 72.0),
            middle,
        )
        for i in range(72)
    ]
    if not any(occupancy) or all(occupancy):
        raise InvalidGeometry(
            "Detailed nut does not show alternating helical material/cavity at mid-radius."
        )

    out_metadata = dict(metadata)
    out_metadata.update(
        {
            "generator": {
                NutGeometry.HEX: "detailed_normal_hex_nut",
                NutGeometry.THIN_HEX: "detailed_thin_hex_nut",
                NutGeometry.FLANGED: "detailed_smooth_flanged_nut",
            }[expected_variant],
            "thread_representation": "detailed",
            "requested_thread_representation": "detailed",
            "actual_thread_representation": "detailed",
            "thread_envelope": "genuine_right_hand_internal_helical_cavity",
            "non_helical": False,
            "functional_thread": False,
            "detailed_cavity_interval_mm": [0.0, m],
            "detailed_numerical_overlength_mm": cavity.diagnostics.numerical_overlength_mm,
            "detailed_phase_correction_deg": cavity.diagnostics.phase_correction_deg,
            "detailed_canonical_root_angle_deg": 0.0,
            "internal_major_diameter_mm": profile.nominal_diameter_mm,
            "internal_pitch_diameter_mm": profile.pitch_diameter_mm,
            "internal_minor_diameter_mm": profile.internal_minor_diameter_mm,
            "internal_crest_width_mm": profile.crest_width_mm,
            "internal_root_width_mm": profile.root_width_mm,
            "internal_flank_width_mm": profile.flank_width_mm,
            "internal_included_flank_angle_deg": profile.included_flank_angle_deg,
            "internal_lead_mm": profile.pitch_mm,
            "detailed_simplified_volume_mm3": float(simplified.solid.Volume()),
            "detailed_cavity_volume_mm3": float(cavity.solid.Volume()),
            "detailed_cavity_analytical_mm3": profile.expected_cavity_volume_mm3,
            "detailed_overlap_volume_mm3": overlap_volume,
            "detailed_removed_volume_mm3": removed_volume,
            "detailed_final_volume_mm3": volume,
            "detailed_added_volume_mm3": added_volume,
            "detailed_outside_cavity_removed_mm3": outside_cavity_volume,
            "detailed_volume_accounting_residual_mm3": accounting_residual,
            "notes": [
                "Synthetic Detailed normal hex nut; no ISO/DIN, fit, strength or production claim.",
                "Simplified mechanical envelope is preserved; only the internal cavity is removed.",
                "Detailed remains unavailable through the public application.",
            ],
        }
    )
    return DetailedHexNutGeometry(
        solid=detailed,
        simplified=simplified,
        cavity=cavity,
        metadata=out_metadata,
    )


def build_detailed_normal_hex_nut(
    resolved: ResolvedFastener,
) -> DetailedHexNutGeometry:
    """Build Detailed = existing Simplified normal hex nut minus accepted cavity."""
    return _build_detailed_hex_nut(resolved, NutGeometry.HEX)


def build_detailed_thin_hex_nut(
    resolved: ResolvedFastener,
) -> DetailedHexNutGeometry:
    """Build Detailed = existing Simplified thin hex nut minus accepted cavity."""
    return _build_detailed_hex_nut(resolved, NutGeometry.THIN_HEX)


def build_detailed_smooth_flanged_nut(
    resolved: ResolvedFastener,
) -> DetailedHexNutGeometry:
    """Build Detailed = existing Simplified smooth flanged nut minus cavity."""
    return _build_detailed_hex_nut(resolved, NutGeometry.FLANGED)


def build_detailed_hex_nut(
    resolved: ResolvedFastener,
) -> DetailedHexNutGeometry:
    """Explicitly dispatch Detailed integration for supported nut variants."""
    if resolved.category is ComponentCategory.NUT:
        if resolved.variant.nut_geometry == NutGeometry.HEX.value:
            return build_detailed_normal_hex_nut(resolved)
        if resolved.variant.nut_geometry == NutGeometry.THIN_HEX.value:
            return build_detailed_thin_hex_nut(resolved)
        if resolved.variant.nut_geometry == NutGeometry.FLANGED.value:
            return build_detailed_smooth_flanged_nut(resolved)
    raise UnsupportedComponentGeometry(
        "Detailed integration supports normal, thin and smooth flanged hexagonal nuts only.",
        field="variant.geometry",
        dataset_id=resolved.standard.dataset_id,
        details={"geometry": resolved.variant.nut_geometry},
    )


__all__ = [
    "DetailedHexNutGeometry",
    "build_detailed_hex_nut",
    "build_detailed_normal_hex_nut",
    "build_detailed_smooth_flanged_nut",
    "build_detailed_thin_hex_nut",
]
