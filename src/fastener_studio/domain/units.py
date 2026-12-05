"""Deterministic numeric representation for the domain layer.

Lengths are integers in micrometres (1 mm = 1000 µm); angles are integers in
millidegrees (1° = 1000 mdeg). Nothing is stored as a float, so ``8``, ``8.0``
and ``8.00`` are the same key, and pitch matching is exact rather than
epsilon-based. JSON accepts numbers or strings with at most three decimals; the
parser refuses anything that would need rounding.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation

MICROMETRES_PER_MILLIMETRE = 1000
MILLIDEGREES_PER_DEGREE = 1000

MAX_LENGTH_UM = 100_000 * MICROMETRES_PER_MILLIMETRE  # 100 m, sanity bound
MAX_ANGLE_MDEG = 180 * MILLIDEGREES_PER_DEGREE

_DECIMAL_RE = re.compile(r"^[+-]?\d+(?:\.\d{1,3})?$")


class QuantityError(ValueError):
    """A dimensional value is not representable in the canonical integer form."""


def _to_decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise QuantityError(f"{field} must be a number, not a boolean.")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise QuantityError(f"{field} must be finite.")
        return Decimal(str(value))
    if isinstance(value, str):
        text = value.strip()
        if not _DECIMAL_RE.fullmatch(text):
            raise QuantityError(
                f"{field} must be a decimal with at most three fractional digits, got {value!r}."
            )
        try:
            return Decimal(text)
        except InvalidOperation as exc:  # pragma: no cover - regex guards this
            raise QuantityError(f"{field} is not a valid decimal number.") from exc
    raise QuantityError(f"{field} must be a number or a decimal string.")


def _scaled_integer(value: object, field: str, scale: int) -> int:
    decimal = _to_decimal(value, field)
    scaled = decimal * scale
    if scaled != scaled.to_integral_value():
        raise QuantityError(
            f"{field} has more precision than the canonical representation allows "
            f"(at most three decimal places)."
        )
    return int(scaled)


def parse_length_um(value: object, *, field: str = "length", allow_zero: bool = False) -> int:
    """Parse a millimetre value into integer micrometres."""

    result = _scaled_integer(value, field, MICROMETRES_PER_MILLIMETRE)
    if result < 0 or (result == 0 and not allow_zero):
        raise QuantityError(f"{field} must be {'non-negative' if allow_zero else 'positive'}.")
    if result > MAX_LENGTH_UM:
        raise QuantityError(f"{field} exceeds the sanity bound of 100 m.")
    return result


def parse_angle_mdeg(
    value: object, *, field: str = "angle", allow_zero: bool = False
) -> int:
    """Parse a degree value into integer millidegrees."""

    result = _scaled_integer(value, field, MILLIDEGREES_PER_DEGREE)
    if result < 0 or (result == 0 and not allow_zero) or result >= MAX_ANGLE_MDEG:
        raise QuantityError(
            f"{field} must be {'non-negative' if allow_zero else 'strictly'} "
            "and less than 180 degrees."
        )
    return result


def _format_scaled(value: int, scale: int) -> str:
    sign = "-" if value < 0 else ""
    whole, fraction = divmod(abs(value), scale)
    if fraction == 0:
        return f"{sign}{whole}.0"
    digits = f"{fraction:03d}".rstrip("0")
    return f"{sign}{whole}.{digits}"


def format_mm(value_um: int) -> str:
    """Canonical decimal millimetre string, e.g. 8000 -> '8.0', 1250 -> '1.25'."""

    return _format_scaled(value_um, MICROMETRES_PER_MILLIMETRE)


def format_degrees(value_mdeg: int) -> str:
    """Canonical degree string, e.g. 90000 -> '90.0', 82500 -> '82.5'."""

    return _format_scaled(value_mdeg, MILLIDEGREES_PER_DEGREE)


def format_quantity(value: int, unit: str) -> str:
    if unit == "mm":
        return format_mm(value)
    if unit == "deg":
        return format_degrees(value)
    raise ValueError(f"unknown unit {unit!r}")
