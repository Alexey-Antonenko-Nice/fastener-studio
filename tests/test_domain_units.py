"""Canonical numeric representation: integer micrometres and millidegrees."""

from __future__ import annotations

import pytest

from fastener_studio.domain.units import (
    QuantityError,
    format_degrees,
    format_mm,
    format_quantity,
    parse_angle_mdeg,
    parse_length_um,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("8", 8000),
        ("8.0", 8000),
        ("8.00", 8000),
        (8, 8000),
        (8.0, 8000),
        ("1.25", 1250),
        ("0.001", 1),
        ("0.5", 500),
        ("100", 100000),
    ],
)
def test_parse_length_accepts_canonical_values(value, expected) -> None:
    assert parse_length_um(value) == expected


@pytest.mark.parametrize(
    "value",
    [0, -1, "-1", "0", float("nan"), float("inf"), float("-inf"), True, "abc", "1.2345", "1e3", "", None, []],
)
def test_parse_length_rejects_invalid_values(value) -> None:
    with pytest.raises(QuantityError):
        parse_length_um(value)


def test_parse_length_refuses_silent_rounding_of_float_input() -> None:
    with pytest.raises(QuantityError):
        parse_length_um(8.0000001)


@pytest.mark.parametrize(("value", "expected"), [("90", 90000), (82.5, 82500), ("118.0", 118000)])
def test_parse_angle_accepts_canonical_values(value, expected) -> None:
    assert parse_angle_mdeg(value) == expected


@pytest.mark.parametrize("value", [0, "180", -90, "90.0001", True, "abc"])
def test_parse_angle_rejects_invalid_values(value) -> None:
    with pytest.raises(QuantityError):
        parse_angle_mdeg(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (8000, "8.0"),
        (1250, "1.25"),
        (100, "0.1"),
        (999999, "999.999"),
        (100000, "100.0"),
    ],
)
def test_format_mm_is_canonical(value: int, expected: str) -> None:
    assert format_mm(value) == expected


def test_format_degrees_and_quantity() -> None:
    assert format_degrees(90000) == "90.0"
    assert format_degrees(82500) == "82.5"
    assert format_quantity(8000, "mm") == "8.0"
    assert format_quantity(90000, "deg") == "90.0"
    with pytest.raises(ValueError):
        format_quantity(1, "cm")


def test_equal_values_are_equal_keys() -> None:
    assert parse_length_um("8") == parse_length_um("8.0") == parse_length_um("8.00") == 8000
    assert parse_length_um("1.25") == parse_length_um("1.250") == 1250
    assert format_mm(parse_length_um("8.000")) == "8.0"
