"""Reusable isolated internal helical cavity and cylindrical specimen builders.

The construction is the recovered M2.4.1 Candidate A: a refined-D-derived
helical cavity solid subtracted from a plain cylindrical envelope. The external
Detailed generator is not called. This module is not wired into the public API.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

import cadquery as cq
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

from .construction import _direct_solid
from .internal_parameters import (
    CylindricalInternalSpecimenParameters,
    InternalConstructionParameters,
    InternalHelicalConstructionError,
    InternalHelicalProfile,
    InternalThreadParameters,
    canonical_phase_correction_deg,
    resolve_internal_profile,
)
from .parameters import HelicalProfile

_VOLUME_TOLERANCE = 0.02
_BOX_TOLERANCE_MM = 2e-3


@dataclass(frozen=True, slots=True)
class InternalCavityDiagnostics:
    profile: InternalHelicalProfile
    construction: InternalConstructionParameters
    phase_correction_deg: float
    canonical_root_angle_deg: float
    intended_interval_mm: tuple[float, float]
    numerical_overlength_mm: float
    turns: int
    cavity_volume_mm3: float
    expected_cavity_volume_mm3: float
    timings_ms: dict[str, float]
    algorithm_revision: str


@dataclass(frozen=True, slots=True)
class InternalCavityResult:
    solid: Any
    diagnostics: InternalCavityDiagnostics


@dataclass(frozen=True, slots=True)
class InternalSpecimenDiagnostics:
    profile: InternalHelicalProfile
    construction: InternalConstructionParameters
    outer_diameter_mm: float
    phase_correction_deg: float
    canonical_root_angle_deg: float
    intended_interval_mm: tuple[float, float]
    numerical_overlength_mm: float
    material_volume_mm3: float
    expected_material_volume_mm3: float
    cavity_volume_mm3: float
    expected_cavity_volume_mm3: float
    timings_ms: dict[str, float]
    algorithm_revision: str


@dataclass(frozen=True, slots=True)
class InternalSpecimenResult:
    solid: Any
    cavity: InternalCavityResult
    diagnostics: InternalSpecimenDiagnostics


def _cavity_profile(profile: InternalHelicalProfile) -> HelicalProfile:
    """Map the internal material profile to the cavity-tool radial profile.

    The cavity tool's maximum radius is the internal material root. Thus the
    tool's major plateau width is the internal root width (P/8), its minor
    plateau width is the internal crest width (P/4), and the flanks are 5P/16.
    """
    return HelicalProfile(
        nominal_diameter_mm=profile.nominal_diameter_mm,
        pitch_mm=profile.pitch_mm,
        length_mm=profile.length_mm,
        fundamental_height_mm=profile.fundamental_height_mm,
        pitch_diameter_mm=profile.pitch_diameter_mm,
        internal_minor_diameter_mm=profile.internal_minor_diameter_mm,
        root_diameter_mm=profile.internal_minor_diameter_mm,
        major_radius_mm=profile.major_radius_mm,
        root_radius_mm=profile.minor_radius_mm,
        crest_width_mm=profile.root_width_mm,
        root_width_mm=profile.crest_width_mm,
        flank_width_mm=profile.flank_width_mm,
        radial_depth_mm=profile.radial_depth_mm,
        included_flank_angle_deg=profile.included_flank_angle_deg,
        right_hand=profile.right_hand,
        starts=profile.starts,
    )


def _inside(shape: Any, x: float, y: float, z: float) -> bool:
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    classifier.Perform(gp_Pnt(x, y, z), 1e-6)
    return classifier.State() == TopAbs_IN


def _validate_cavity(
    solid: Any, profile: InternalHelicalProfile, reference: float
) -> float:
    if not solid.isValid():
        raise InternalHelicalConstructionError("Internal cavity is not a valid B-rep.")
    if len(solid.Solids()) != 1:
        raise InternalHelicalConstructionError(
            "Internal cavity must contain exactly one solid.",
            details={"solid_count": len(solid.Solids())},
        )
    if len(solid.Shells()) != 1:
        raise InternalHelicalConstructionError(
            "Internal cavity must contain exactly one shell.",
            details={"shell_count": len(solid.Shells())},
        )
    if len(solid.Faces()) <= 4:
        raise InternalHelicalConstructionError(
            "Internal cavity has primitive/unthreaded topology.",
            details={"face_count": len(solid.Faces())},
        )
    box = solid.BoundingBox()
    if abs(box.zmin - reference) > _BOX_TOLERANCE_MM or abs(
        box.zmax - (reference + profile.length_mm)
    ) > _BOX_TOLERANCE_MM:
        raise InternalHelicalConstructionError(
            "Internal cavity axial interval is incorrect.",
            details={
                "zmin": box.zmin,
                "zmax": box.zmax,
                "expected_zmin": reference,
                "expected_zmax": reference + profile.length_mm,
            },
        )
    if abs(box.xlen - profile.nominal_diameter_mm) > _BOX_TOLERANCE_MM or abs(
        box.ylen - profile.nominal_diameter_mm
    ) > _BOX_TOLERANCE_MM:
        raise InternalHelicalConstructionError(
            "Internal cavity radial envelope is incorrect.",
            details={"xlen": box.xlen, "ylen": box.ylen},
        )
    volume = float(solid.Volume())
    if not math.isfinite(volume) or volume <= 0:
        raise InternalHelicalConstructionError(
            "Internal cavity volume is not finite and positive."
        )
    expected = profile.expected_cavity_volume_mm3
    if abs(volume - expected) / expected > _VOLUME_TOLERANCE:
        raise InternalHelicalConstructionError(
            "Internal cavity volume differs from the analytical cavity.",
            details={
                "actual_volume_mm3": volume,
                "expected_volume_mm3": expected,
                "relative_deviation": abs(volume - expected) / expected,
            },
        )
    return volume


def build_internal_cavity(
    parameters: InternalThreadParameters,
    construction: InternalConstructionParameters | None = None,
) -> InternalCavityResult:
    """Build the reusable right-hand internal-thread cavity tool.

    The returned solid occupies ``[z_ref, z_ref + L]`` and is phase-normalized
    so the centre of the maximum-radius internal root plateau lies on +X at
    the lower reference plane.
    """
    construction = construction or InternalConstructionParameters()
    profile = resolve_internal_profile(parameters)
    cavity_profile = _cavity_profile(profile)
    timings: dict[str, float] = {}
    started = time.perf_counter()
    try:
        raw, direct_timings, turns = _direct_solid(
            cavity_profile, construction, profile.length_mm
        )
    except Exception as exc:
        raise InternalHelicalConstructionError(
            f"Internal helical band construction failed: {exc}",
            details={"stage": "band"},
        ) from exc
    timings.update({key: float(value) for key, value in direct_timings.items()})
    raw = raw.translate(cq.Vector(0.0, 0.0, profile.length_mm))

    phase_deg = canonical_phase_correction_deg(
        construction.overlength_mm, profile.pitch_mm
    )
    started_phase = time.perf_counter()
    try:
        solid = raw.rotate(
            cq.Vector(0.0, 0.0, 0.0), cq.Vector(0.0, 0.0, 1.0), phase_deg
        )
    except Exception as exc:
        raise InternalHelicalConstructionError(
            f"Canonical phase normalization failed: {exc}",
            details={"stage": "phase"},
        ) from exc
    timings["phase_rotation_ms"] = (time.perf_counter() - started_phase) * 1000.0
    solid = solid.translate(cq.Vector(0.0, 0.0, parameters.axial_reference_mm))

    started_validation = time.perf_counter()
    volume = _validate_cavity(
        solid, profile, float(parameters.axial_reference_mm)
    )
    timings["validation_ms"] = (time.perf_counter() - started_validation) * 1000.0
    timings["total_ms"] = (time.perf_counter() - started) * 1000.0
    diagnostics = InternalCavityDiagnostics(
        profile=profile,
        construction=construction,
        phase_correction_deg=phase_deg,
        canonical_root_angle_deg=0.0,
        intended_interval_mm=(
            float(parameters.axial_reference_mm),
            float(parameters.axial_reference_mm) + profile.length_mm,
        ),
        numerical_overlength_mm=construction.overlength_mm,
        turns=turns,
        cavity_volume_mm3=volume,
        expected_cavity_volume_mm3=profile.expected_cavity_volume_mm3,
        timings_ms=timings,
        algorithm_revision=construction.algorithm_revision,
    )
    return InternalCavityResult(solid=solid, diagnostics=diagnostics)


def _validate_specimen(
    solid: Any,
    profile: InternalHelicalProfile,
    outer_diameter_mm: float,
    reference: float,
) -> float:
    if not solid.isValid():
        raise InternalHelicalConstructionError(
            "Internal threaded specimen is not a valid B-rep."
        )
    if len(solid.Solids()) != 1:
        raise InternalHelicalConstructionError(
            "Internal threaded specimen must contain exactly one solid.",
            details={"solid_count": len(solid.Solids())},
        )
    if len(solid.Shells()) != 1:
        raise InternalHelicalConstructionError(
            "Internal threaded specimen must contain exactly one shell.",
            details={"shell_count": len(solid.Shells())},
        )
    if len(solid.Faces()) <= 4:
        raise InternalHelicalConstructionError(
            "Internal threaded specimen has primitive topology.",
            details={"face_count": len(solid.Faces())},
        )
    box = solid.BoundingBox()
    if abs(box.zmin - reference) > _BOX_TOLERANCE_MM or abs(
        box.zmax - (reference + profile.length_mm)
    ) > _BOX_TOLERANCE_MM:
        raise InternalHelicalConstructionError(
            "Internal specimen axial interval is incorrect.",
            details={"zmin": box.zmin, "zmax": box.zmax},
        )
    if abs(box.xlen - outer_diameter_mm) > _BOX_TOLERANCE_MM or abs(
        box.ylen - outer_diameter_mm
    ) > _BOX_TOLERANCE_MM:
        raise InternalHelicalConstructionError(
            "Internal specimen outer envelope is incorrect.",
            details={"xlen": box.xlen, "ylen": box.ylen},
        )
    volume = float(solid.Volume())
    if not math.isfinite(volume) or volume <= 0:
        raise InternalHelicalConstructionError(
            "Internal specimen volume is not finite and positive."
        )
    expected = profile.expected_material_volume_mm3(outer_diameter_mm)
    if abs(volume - expected) / expected > _VOLUME_TOLERANCE:
        raise InternalHelicalConstructionError(
            "Internal specimen material volume differs from the analytical volume.",
            details={
                "actual_volume_mm3": volume,
                "expected_volume_mm3": expected,
                "relative_deviation": abs(volume - expected) / expected,
            },
        )
    ro = outer_diameter_mm / 2.0
    for z in (
        reference + 0.05,
        reference + profile.length_mm / 2.0,
        reference + profile.length_mm - 0.05,
    ):
        if _inside(solid, 0.0, 0.0, z):
            raise InternalHelicalConstructionError(
                "Internal specimen bore is not open at the axis.",
                details={"z": z},
            )
    if _inside(solid, ro + 0.2, 0.0, reference + profile.length_mm / 2.0):
        raise InternalHelicalConstructionError(
            "Internal specimen has material outside the outer cylinder."
        )
    return volume


def build_threaded_cylinder(
    parameters: CylindricalInternalSpecimenParameters,
    construction: InternalConstructionParameters | None = None,
) -> InternalSpecimenResult:
    """Build a plain cylindrical specimen from the reusable cavity tool."""
    construction = construction or InternalConstructionParameters()
    profile = parameters.profile
    cavity = build_internal_cavity(parameters.thread, construction)
    timings = dict(cavity.diagnostics.timings_ms)
    started = time.perf_counter()
    ro = parameters.outer_diameter_mm / 2.0
    blank = cq.Solid.makeCylinder(
        ro,
        profile.length_mm,
        cq.Vector(0.0, 0.0, parameters.axial_reference_mm),
        cq.Vector(0.0, 0.0, 1.0),
    )
    material = blank.cut(cavity.solid)
    timings["blank_and_cut_ms"] = (time.perf_counter() - started) * 1000.0
    started_validation = time.perf_counter()
    volume = _validate_specimen(
        material,
        profile,
        parameters.outer_diameter_mm,
        float(parameters.axial_reference_mm),
    )
    timings["specimen_validation_ms"] = (
        time.perf_counter() - started_validation
    ) * 1000.0
    timings["specimen_total_ms"] = sum(timings.values())
    diagnostics = InternalSpecimenDiagnostics(
        profile=profile,
        construction=construction,
        outer_diameter_mm=parameters.outer_diameter_mm,
        phase_correction_deg=cavity.diagnostics.phase_correction_deg,
        canonical_root_angle_deg=0.0,
        intended_interval_mm=cavity.diagnostics.intended_interval_mm,
        numerical_overlength_mm=cavity.diagnostics.numerical_overlength_mm,
        material_volume_mm3=volume,
        expected_material_volume_mm3=profile.expected_material_volume_mm3(
            parameters.outer_diameter_mm
        ),
        cavity_volume_mm3=cavity.diagnostics.cavity_volume_mm3,
        expected_cavity_volume_mm3=profile.expected_cavity_volume_mm3,
        timings_ms=timings,
        algorithm_revision=construction.algorithm_revision,
    )
    return InternalSpecimenResult(
        solid=material, cavity=cavity, diagnostics=diagnostics
    )


__all__ = [
    "InternalCavityDiagnostics",
    "InternalCavityResult",
    "InternalSpecimenDiagnostics",
    "InternalSpecimenResult",
    "build_internal_cavity",
    "build_threaded_cylinder",
]
