"""Focused tests for the independent plain-washer generator."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import WasherGeometry as WasherType, WasherSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import (
    InconsistentGeometryDimension,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import validate_step_round_trip, validate_washer_geometry
from fastener_studio.geometry.washer import WasherGeometry, build_plain_washer
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def washer_resolved(catalogue, diameter: str = "6", geometry: str = "flat"):
    return resolve(
        catalogue,
        WasherSelection(
            geometry=geometry,
            diameter_um=MM(diameter),
            form="A",
            standard_preference=StandardPreference("SYNTH", "9075"),
        ),
    )


def with_dimension(resolved, key: str, value_um: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_um=value_um)
    return replace(resolved, dimensions=dimensions)


def without_dimension(resolved, key: str):
    dimensions = dict(resolved.dimensions)
    dimensions.pop(key)
    return replace(resolved, dimensions=dimensions)


@pytest.mark.parametrize(
    ("diameter", "geometry", "series"),
    [
        ("3", "flat", "normal"),
        ("4", "flat", "normal"),
        ("6", "flat", "normal"),
        ("6", "large_flat", "large"),
        ("10", "flat", "normal"),
        ("10", "large_flat", "large"),
        ("12", "flat", "normal"),
    ],
)
def test_normal_and_large_washers_are_valid(catalogue, diameter, geometry, series) -> None:
    resolved = washer_resolved(catalogue, diameter, geometry)
    washer = build_plain_washer(resolved)
    report = validate_washer_geometry(washer, resolved)
    assert report["ok"], report["problems"]
    assert washer.metadata["washer_series"] == series
    assert washer.metadata["thread_representation"] == "not_applicable"
    assert washer.metadata["thread_applicable"] is False
    assert washer.metadata["production_supported"] is False
    box = washer.solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=1e-6)
    assert box.zmax == pytest.approx(washer.metadata["thickness_mm"], abs=1e-6)
    assert box.xlen == pytest.approx(washer.metadata["outer_diameter_mm"], abs=1e-6)
    assert len(washer.solid.Solids()) == 1


def test_analytical_volume_and_open_concentric_bore(catalogue) -> None:
    resolved = washer_resolved(catalogue)
    washer = build_plain_washer(resolved)
    metadata = washer.metadata
    expected = (
        3.141592653589793
        * metadata["thickness_mm"]
        * (metadata["outer_diameter_mm"] ** 2 - metadata["inner_diameter_mm"] ** 2)
        / 4.0
    )
    assert washer.solid.Volume() == pytest.approx(expected, rel=1e-6)
    report = validate_washer_geometry(washer, resolved)
    assert report["ok"]
    assert report["analytical_volume_mm3"] == pytest.approx(expected)


def test_unsupported_washer_form_is_rejected(catalogue) -> None:
    resolved = resolve(
        catalogue,
        WasherSelection(
            geometry="split_spring",
            diameter_um=MM("8"),
            standard_preference=StandardPreference("SYNTH", "9041"),
        ),
    )
    with pytest.raises(UnsupportedComponentGeometry):
        build_plain_washer(resolved)


def test_visual_thread_option_is_rejected_for_a_washer(catalogue) -> None:
    resolved = washer_resolved(catalogue)
    with pytest.raises(UnsupportedThreadRepresentation):
        build_plain_washer(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))


def test_missing_dimension_and_invalid_dimensions_are_rejected(catalogue) -> None:
    resolved = washer_resolved(catalogue)
    with pytest.raises(MissingGeometryDimension):
        build_plain_washer(without_dimension(resolved, "hole_diameter"))
    with pytest.raises(InconsistentGeometryDimension):
        build_plain_washer(with_dimension(resolved, "hole_diameter", 12_000))
    with pytest.raises(InconsistentGeometryDimension):
        build_plain_washer(with_dimension(resolved, "external_diameter", 5_000))
    with pytest.raises(InconsistentGeometryDimension):
        build_plain_washer(with_dimension(resolved, "thickness", 0))


def test_filled_eccentric_and_translated_washers_fail_validation(catalogue) -> None:
    import cadquery as cq

    resolved = washer_resolved(catalogue)
    base = build_plain_washer(resolved)
    metadata = dict(base.metadata)
    outer = metadata["outer_diameter_mm"]
    inner = metadata["inner_diameter_mm"]
    thickness = metadata["thickness_mm"]

    filled = cq.Solid.makeCylinder(outer / 2.0, thickness, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    assert not validate_washer_geometry(WasherGeometry(filled, metadata), resolved)["ok"]

    eccentric = cq.Solid.makeCylinder(outer / 2.0, thickness, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1)).cut(
        cq.Solid.makeCylinder(inner / 2.0, thickness + 1.0, cq.Vector(1.0, 0, 0), cq.Vector(0, 0, 1))
    )
    assert not validate_washer_geometry(WasherGeometry(eccentric, metadata), resolved)["ok"]

    translated = base.solid.translate((2.0, 0, 0))
    assert not validate_washer_geometry(WasherGeometry(translated, metadata), resolved)["ok"]


def test_step_round_trip_preserves_washer_geometry(catalogue, tmp_path: Path) -> None:
    resolved = washer_resolved(catalogue, "10", "large_flat")
    washer = build_plain_washer(resolved)
    report = validate_step_round_trip(washer.solid, tmp_path / "washer.step")
    assert report["ok"]
    assert report["size_bytes"] > 0


def test_unsupported_washer_dimensions_are_rejected(catalogue) -> None:
    from fastener_studio.domain.dataset import Dimension

    resolved = washer_resolved(catalogue)
    dimensions = dict(resolved.dimensions)
    dimensions["tooth_height"] = Dimension(key="tooth_height", unit="mm", nominal=500)
    with pytest.raises(UnsupportedComponentGeometry):
        build_plain_washer(replace(resolved, dimensions=dimensions))
