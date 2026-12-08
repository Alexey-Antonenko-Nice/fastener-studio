"""Independent geometry contract for isolated external threaded bodies."""
from __future__ import annotations

import math
from typing import Any

from ..errors import InvalidGeometry
from .parameters import HelicalProfile

# The construction profile is expected within this relative volume band; this
# rejects a plain cylinder or disconnected/incorrect geometry while allowing
# the measured B-rep approximation.
_VOLUME_RELATIVE_TOLERANCE = 0.02
_BOX_TOLERANCE_MM = 2e-3


def validate_helical_solid(
    solid: Any, profile: HelicalProfile, *, axial_reference_mm: float = 0.0
) -> tuple[int, int, dict[str, float], float]:
    """Validate one closed threaded body and return counts/bbox/volume.

    A valid plain cylinder is not accepted: the volume must be close to the
    researched external-thread reference and the face topology must contain
    more than the three faces of a primitive cylinder.
    """
    if not solid.isValid():
        raise InvalidGeometry("Helical reconstruction is not a valid B-rep.")
    solids = len(solid.Solids())
    shells = len(solid.Shells())
    if solids != 1:
        raise InvalidGeometry(
            "Helical reconstruction must contain exactly one solid.",
            details={"solid_count": solids},
        )
    if shells != 1:
        raise InvalidGeometry(
            "Helical reconstruction must contain exactly one shell.",
            details={"shell_count": shells},
        )
    if len(solid.Faces()) <= 4:
        raise InvalidGeometry(
            "Helical reconstruction has primitive/unthreaded face topology.",
            details={"face_count": len(solid.Faces())},
        )
    bbox = solid.BoundingBox()
    actual = [bbox.xmin, bbox.xmax, bbox.ymin, bbox.ymax, bbox.zmin, bbox.zmax]
    expected_zmin = float(axial_reference_mm) - profile.length_mm
    expected_zmax = float(axial_reference_mm)
    if abs(bbox.zmin - expected_zmin) > _BOX_TOLERANCE_MM or abs(
        bbox.zmax - expected_zmax
    ) > _BOX_TOLERANCE_MM:
        raise InvalidGeometry(
            "Helical axial envelope does not match the requested length/reference.",
            details={
                "expected_zmin": expected_zmin,
                "expected_zmax": expected_zmax,
                "actual_zmin": bbox.zmin,
                "actual_zmax": bbox.zmax,
            },
        )
    if abs(bbox.xlen - profile.nominal_diameter_mm) > _BOX_TOLERANCE_MM or abs(
        bbox.ylen - profile.nominal_diameter_mm
    ) > _BOX_TOLERANCE_MM:
        raise InvalidGeometry(
            "Helical major-diameter envelope is incorrect.",
            details={
                "expected_diameter_mm": profile.nominal_diameter_mm,
                "xlen_mm": bbox.xlen,
                "ylen_mm": bbox.ylen,
            },
        )
    volume = float(solid.Volume())
    if not math.isfinite(volume) or volume <= 0:
        raise InvalidGeometry("Helical volume is not finite and positive.")
    expected_volume = profile.expected_volume_mm3
    relative = abs(volume - expected_volume) / expected_volume
    if relative > _VOLUME_RELATIVE_TOLERANCE:
        raise InvalidGeometry(
            "Helical volume differs from the researched thread reference.",
            details={
                "expected_volume_mm3": expected_volume,
                "actual_volume_mm3": volume,
                "relative_deviation": relative,
            },
        )
    return solids, shells, {
        "xmin": bbox.xmin,
        "xmax": bbox.xmax,
        "ymin": bbox.ymin,
        "ymax": bbox.ymax,
        "zmin": bbox.zmin,
        "zmax": bbox.zmax,
    }, volume


__all__ = ["validate_helical_solid"]
