"""Explicit conversion between canonical domain units and CAD millimetres.

The domain stores lengths as integer micrometres and angles as integer
millidegrees. The CAD kernel works in millimetres and degrees. Conversion is
always explicit at the geometry boundary; there is no ambient unit state and no
implicit factor applied by a helper that also validates dimensions.
"""

from __future__ import annotations


def micrometres_to_millimetres(value_um: int) -> float:
    """Convert integer micrometres to millimetres (1 mm = 1000 Âµm)."""

    return value_um / 1000.0


def millidegrees_to_degrees(value_mdeg: int) -> float:
    """Convert integer millidegrees to degrees (1 deg = 1000 mdeg)."""

    return value_mdeg / 1000.0


__all__ = ["micrometres_to_millimetres", "millidegrees_to_degrees"]
