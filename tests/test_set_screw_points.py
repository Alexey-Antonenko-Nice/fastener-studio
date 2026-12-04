"""Regression tests for the corrected synthetic set-screw flat point."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import DriveType, PointGeometry, SetScrewSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.set_screw import build_set_screw
from fastener_studio.geometry.validation import validate_set_screw_geometry, validate_step_round_trip
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def resolve_point(catalogue, point, drive=DriveType.INTERNAL_HEX, standard="9080", size="6", length="12"):
    pitch = {"3": "0.5", "4": "0.7", "5": "0.8", "6": "1", "8": "1.25", "10": "1.5", "12": "1.75"}[size]
    return resolve(
        catalogue,
        SetScrewSelection(
            point=point,
            drive=drive,
            diameter_um=MM(size),
            pitch_um=MM(pitch),
            length_um=MM(length),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )


def terminal_measurements(geometry):
    shape = geometry.solid
    box = shape.BoundingBox()
    vertices = [v for v in shape.Vertices() if abs(v.Z - box.zmin) < 1e-4]
    assert vertices
    face_radius = max(math.hypot(v.X, v.Y) for v in vertices)
    planar_faces = []
    for face in shape.Faces():
        bounds = face.BoundingBox()
        if (
            face.geomType() == "PLANE"
            and abs(bounds.zmin - box.zmin) < 1e-4
            and abs(bounds.zmax - box.zmin) < 1e-4
        ):
            planar_faces.append(face.Area())
    return {
        "face_diameter": face_radius * 2.0,
        "face_area": max(planar_faces),
        "zmin": box.zmin,
        "zmax": box.zmax,
        "volume": shape.Volume(),
    }


@pytest.mark.parametrize("drive,standard", [(DriveType.INTERNAL_HEX, "9080"), (DriveType.SLOTTED, "9081")])
@pytest.mark.parametrize("representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_flat_and_cone_are_distinct(catalogue, drive, standard, representation):
    flat = build_set_screw(
        resolve_point(catalogue, PointGeometry.FLAT, drive, standard),
        GeometryOptions(thread_representation=representation),
    )
    cone = build_set_screw(
        resolve_point(catalogue, PointGeometry.CONE, drive, standard),
        GeometryOptions(thread_representation=representation),
    )
    f = terminal_measurements(flat)
    c = terminal_measurements(cone)
    assert f["face_diameter"] == pytest.approx(4.8, abs=1e-6)
    assert c["face_diameter"] == pytest.approx(3.2, abs=1e-6)
    assert f["face_area"] > c["face_area"] * 2.0
    assert flat.metadata["point_axial_extent_mm"] == pytest.approx(0.6, abs=1e-9)
    assert cone.metadata["point_axial_extent_mm"] == pytest.approx(1.4, abs=1e-9)
    assert flat.metadata["point_axial_extent_mm"] < cone.metadata["point_axial_extent_mm"]
    for geometry, point, face, volume in (
        (flat, PointGeometry.FLAT, f, f["volume"]),
        (cone, PointGeometry.CONE, c, c["volume"]),
    ):
        assert validate_set_screw_geometry(geometry, resolve_point(catalogue, point, drive, standard))["ok"]
        assert len(geometry.solid.Solids()) == 1
        assert len(geometry.solid.Shells()) == 1
        assert face["zmin"] == pytest.approx(-12.0)
        assert face["zmax"] == pytest.approx(0.0)
        assert math.isfinite(volume) and volume > 0


def test_declared_flat_chamfer_matches_actual_geometry(catalogue):
    geometry = build_set_screw(resolve_point(catalogue, PointGeometry.FLAT))
    measured = terminal_measurements(geometry)
    body_radius = 3.0
    face_radius = measured["face_diameter"] / 2.0
    axial = geometry.metadata["point_axial_extent_mm"]
    assert axial == pytest.approx(body_radius - face_radius, abs=1e-9)
    assert math.degrees(math.atan2(body_radius - face_radius, axial)) == pytest.approx(45.0, abs=1e-9)


def test_flat_point_sizes_build_and_export(catalogue, tmp_path):
    for size, length in (("3", "8"), ("6", "12"), ("10", "16")):
        geometry = build_set_screw(resolve_point(catalogue, PointGeometry.FLAT, size=size, length=length))
        assert geometry.solid.Volume() > 0
        assert geometry.solid.BoundingBox().zmin == pytest.approx(-float(length))
    geometry = build_set_screw(resolve_point(catalogue, PointGeometry.FLAT), GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    assert validate_step_round_trip(geometry.solid, tmp_path / "flat.step")["ok"]


def test_dog_and_cup_terminations_remain_unchanged(catalogue):
    dog = build_set_screw(resolve_point(catalogue, PointGeometry.DOG))
    cup = build_set_screw(resolve_point(catalogue, PointGeometry.CUP))
    assert dog.metadata["point_axial_extent_mm"] == pytest.approx(1.2)
    assert cup.metadata["point_axial_extent_mm"] == pytest.approx(0.9)
    assert cup.metadata["cup_depth_mm"] == pytest.approx(1.05)
    assert cup.metadata["cup_opening_diameter_mm"] == pytest.approx(2.1)
    assert dog.solid.Volume() > 0 and cup.solid.Volume() > 0


def test_cache_identity_changes_with_corrected_flat_dimension(catalogue):
    from fastener_studio.cad.cache import cache_identity
    from fastener_studio.domain.policy import GenerationPolicy

    resolved = resolve_point(catalogue, PointGeometry.FLAT)
    current, namespace = cache_identity(resolved, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT)
    old = replace(
        resolved,
        standard=replace(resolved.standard, dataset_revision="2026-12-04.1"),
        dimensions={
            **resolved.dimensions,
            "point_diameter": replace(resolved.dimensions["point_diameter"], value_um=MM("2.2")),
        },
    )
    previous, previous_namespace = cache_identity(old, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT)
    assert namespace == previous_namespace == "development"
    assert current != previous
