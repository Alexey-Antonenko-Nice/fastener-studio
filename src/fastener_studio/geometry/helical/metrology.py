"""Independent B-rep lead and phase metrology for external helical geometry."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Sequence

import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.gp import gp_Pln

from .parameters import HelicalProfile


@dataclass(frozen=True, slots=True)
class LeadMeasurement:
    lead_mm_per_revolution: float
    handedness: str
    max_phase_residual_mm: float
    rms_phase_residual_mm: float
    intercept_mm: float
    phase_samples: tuple[tuple[float, float], ...]
    angular_positions: int
    root_finding_tolerance_mm: float


def fit_lead_from_phase_samples(
    samples: Sequence[tuple[float, float]],
    nominal_pitch_mm: float,
) -> LeadMeasurement:
    """Fit z = intercept + slope * theta to phase-unwrapped B-rep samples."""
    if len(samples) < 3:
        raise ValueError("at least three angular phase samples are required")
    if nominal_pitch_mm <= 0 or not math.isfinite(nominal_pitch_mm):
        raise ValueError("nominal_pitch_mm must be positive and finite")

    angles = [float(angle) for angle, _ in samples]
    values = [float(value) for _, value in samples]
    unwrapped = [values[0]]
    for value in values[1:]:
        unwrapped_value = value
        while unwrapped_value - unwrapped[-1] > 0.5 * nominal_pitch_mm:
            unwrapped_value -= nominal_pitch_mm
        while unwrapped_value - unwrapped[-1] < -0.5 * nominal_pitch_mm:
            unwrapped_value += nominal_pitch_mm
        unwrapped.append(unwrapped_value)

    mean_angle = sum(angles) / len(angles)
    mean_z = sum(unwrapped) / len(unwrapped)
    denominator = sum((angle - mean_angle) ** 2 for angle in angles)
    if denominator <= 0:
        raise ValueError("angular phase samples have no angular range")
    slope = sum(
        (angle - mean_angle) * (z - mean_z)
        for angle, z in zip(angles, unwrapped)
    ) / denominator
    intercept = mean_z - slope * mean_angle
    residuals = [z - (intercept + slope * angle) for angle, z in zip(angles, unwrapped)]
    rms = math.sqrt(sum(residual * residual for residual in residuals) / len(residuals))
    max_residual = max((abs(residual) for residual in residuals), default=0.0)

    if not all(math.isfinite(value) for value in unwrapped):
        raise ValueError("phase samples are not finite")
    lead = slope * 2.0 * math.pi
    handedness = "right" if lead >= 0 else "left"
    phase_samples = tuple(zip((float(angle) for angle in angles), unwrapped))
    return LeadMeasurement(
        lead_mm_per_revolution=float(lead),
        handedness=handedness,
        max_phase_residual_mm=float(max_residual),
        rms_phase_residual_mm=float(rms),
        intercept_mm=float(intercept),
        phase_samples=phase_samples,
        angular_positions=len(samples),
        root_finding_tolerance_mm=1e-6,
    )


def _sample_pitch_crossings(
    shape: object,
    profile: HelicalProfile,
    angle_rad: float,
    z_min: float,
    z_max: float,
) -> tuple[tuple[float, int], ...]:
    radial = cq.Vector(math.cos(angle_rad), math.sin(angle_rad), 0.0)
    normal = cq.Vector(-math.sin(angle_rad), math.cos(angle_rad), 0.0)
    z_mid = 0.5 * (z_min + z_max)
    axial_length = z_max - z_min
    plane = cq.Face.makePlane(
        length=axial_length,
        width=2.0 * profile.nominal_diameter_mm,
        basePnt=cq.Vector(0.0, 0.0, z_mid),
        dir=normal,
    )
    section = shape.intersect(plane)
    if len(section.Edges()) == 0:
        gp_plane = gp_Pln(
            cq.Vector(0.0, 0.0, z_mid).toPnt(),
            cq.Vector(-math.sin(angle_rad), math.cos(angle_rad), 0.0).toDir(),
        )
        face = BRepBuilderAPI_MakeFace(gp_plane)
        face.Build()
        section_algo = BRepAlgoAPI_Section(shape.wrapped, face.Face())
        section_algo.Build()
        if section_algo.IsDone():
            section = cq.Shape(section_algo.Shape())
    pitch_radius = profile.pitch_radius_mm
    crossings: list[tuple[float, int]] = []

    for edge in section.Edges():
        for index in range(40):
            first = index / 40.0
            second = (index + 1) / 40.0
            try:
                p1 = edge.positionAt(first)
                p2 = edge.positionAt(second)
            except (AttributeError, ValueError, RuntimeError):
                continue
            r1 = p1.x * radial.x + p1.y * radial.y
            r2 = p2.x * radial.x + p2.y * radial.y
            v1 = r1 - pitch_radius
            v2 = r2 - pitch_radius
            if v1 == 0.0:
                z = float(p1.z)
                if z_min <= z <= z_max:
                    crossings.append((z, 1 if v2 >= 0.0 else -1))
            if v1 * v2 < 0.0:
                fraction = abs(v1) / (abs(v1) + abs(v2))
                z = float(p1.z + fraction * (p2.z - p1.z))
                if z_min <= z <= z_max:
                    crossings.append((z, 1 if v2 >= v1 else -1))
    crossings.sort(key=lambda item: item[0])
    unique: list[tuple[float, int]] = []
    for z, sign in crossings:
        if not unique or abs(z - unique[-1][0]) > 1e-4:
            unique.append((z, sign))
    return tuple(unique)


def measure_brep_lead(
    shape: object,
    profile: HelicalProfile,
    *,
    angular_positions_per_revolution: int = 8,
    axial_region_count: int = 3,
) -> tuple[LeadMeasurement, ...]:
    """Measure right-hand lead from radial B-rep section curves."""
    if not shape.isValid():
        raise ValueError("B-rep subject is not a valid shape")
    if len(shape.Solids()) != 1:
        raise ValueError("B-rep subject must contain exactly one solid")
    if angular_positions_per_revolution < 8:
        raise ValueError("at least eight angular positions per revolution are required")

    box = shape.BoundingBox()
    margin = min(profile.pitch_mm, 0.25 * (box.zmax - box.zmin))
    central_min = box.zmin + margin
    central_max = box.zmax - margin
    if central_max <= central_min:
        raise ValueError("central metrology region is empty")

    angles = [
        2.0 * math.pi * (index + 0.25) / angular_positions_per_revolution
        for index in range(angular_positions_per_revolution)
    ]
    regions: list[tuple[float, float]] = []
    for region_index in range(axial_region_count):
        fraction = (region_index + 0.5) / axial_region_count
        center = central_min + fraction * (central_max - central_min)
        half_height = (central_max - central_min) / (2.0 * axial_region_count)
        regions.append((center - half_height, center + half_height))

    measurements: list[LeadMeasurement] = []
    for z_min, z_max in regions:
        candidates = [
            _sample_pitch_crossings(shape, profile, angle, z_min, z_max)
            for angle in angles
        ]
        if any(not values for values in candidates):
            raise ValueError("a radial section has no pitch-radius feature")

        best_measurement: LeadMeasurement | None = None
        for handedness_sign in (1.0, -1.0):
            seed_values = [crossing[0] for crossing in candidates[0]]
            for seed in seed_values:
                samples: list[tuple[float, float]] = [(angles[0], seed)]
                for angle, crossings in zip(angles[1:], candidates[1:]):
                    predicted = seed + handedness_sign * profile.pitch_mm * angle / (
                        2.0 * math.pi
                    )
                    z_value = min(
                        (crossing[0] for crossing in crossings),
                        key=lambda z: abs(
                            z
                            + math.floor((predicted - z) / profile.pitch_mm + 0.5)
                            * profile.pitch_mm
                            - predicted
                        ),
                    )
                    turns = math.floor(
                        (predicted - z_value) / profile.pitch_mm + 0.5
                    )
                    samples.append((angle, z_value + turns * profile.pitch_mm))
                measurement = fit_lead_from_phase_samples(
                    samples, profile.pitch_mm
                )
                if (
                    best_measurement is None
                    or measurement.rms_phase_residual_mm
                    < best_measurement.rms_phase_residual_mm
                ):
                    best_measurement = measurement
        if best_measurement is None:
            raise ValueError("could not fit a lead from radial sections")
        measurements.append(best_measurement)
    return tuple(measurements)


__all__ = [
    "LeadMeasurement",
    "fit_lead_from_phase_samples",
    "measure_brep_lead",
]
