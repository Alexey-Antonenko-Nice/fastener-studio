"""Internal-hex flat-point set screws with genuine helical threads."""
from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest
import cadquery as cq
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    PointGeometry,
    SetScrewSelection,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um as MM
from fastener_studio.export.step import compare_shapes, export_step, import_step
from fastener_studio.geometry.errors import InvalidGeometry, UnsupportedComponentGeometry
from fastener_studio.geometry.helical.errors import HelicalConstructionError
from fastener_studio.geometry.helical.set_screw import build_detailed_set_screw
from fastener_studio.geometry.set_screw import build_set_screw
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def _resolved(catalogue, point="flat", length=8):
    return resolve(
        catalogue,
        SetScrewSelection(
            point=PointGeometry(point),
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM(str(length)),
            standard_preference=StandardPreference("SYNTH", "9080"),
        ),
    )


@pytest.fixture(scope="module")
def resolved(catalogue):
    return _resolved(catalogue)


@pytest.fixture(scope="module")
def detailed(resolved):
    return build_detailed_set_screw(resolved)


def _inside(shape, x, y, z):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    classifier.Perform(gp_Pnt(x, y, z), 1e-5)
    return classifier.State() == TopAbs_IN


def _angular_scan(shape, z, *, radius=2.7, step_deg=5.0):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    values = []
    for index in range(int(round(360.0 / step_deg))):
        angle = math.radians(index * step_deg)
        classifier.Perform(
            gp_Pnt(radius * math.cos(angle), radius * math.sin(angle), z), 1e-6
        )
        values.append(classifier.State() == TopAbs_IN)
    return values


def _boundary_edges(shape):
    vertices, triangles = shape.tessellate(0.02, 0.2)
    positions = [(point.x, point.y, point.z) for point in vertices]
    key = lambda point: (round(point[0], 6), round(point[1], 6), round(point[2], 6))
    edges = {}
    for triangle in triangles:
        for first, second in zip(triangle, (triangle[1], triangle[2], triangle[0])):
            edge = tuple(sorted((key(positions[first]), key(positions[second]))))
            edges[edge] = edges.get(edge, 0) + 1
    return sum(1 for count in edges.values() if count == 1)


def test_set_screw_reference_dimensions(detailed):
    metadata = detailed.metadata
    assert metadata["dataset_id"] == "synth-set-screw-9080"
    assert metadata["dataset_revision"] == "2026-12-07.1"
    assert metadata["standard"] == "SYNTH 9080:2026"
    assert metadata["family"] == "set_screw"
    assert metadata["point_form"] == "flat"
    assert metadata["drive_form"] == "internal_hex"
    assert metadata["diameter_mm"] == pytest.approx(6.0)
    assert metadata["pitch_mm"] == pytest.approx(1.0)
    assert metadata["overall_length_mm"] == pytest.approx(8.0)
    assert metadata["point_diameter_mm"] == pytest.approx(4.8)
    assert metadata["point_axial_extent_mm"] == pytest.approx(0.6)
    assert metadata["helical_construction_interval_z"] == pytest.approx([-8.0, 0.0])
    assert metadata["nominal_thread_interval_z"] == pytest.approx([-7.4, -0.35])
    assert metadata["socket_width_across_flats_mm"] == pytest.approx(3.0)
    assert metadata["socket_depth_mm"] == pytest.approx(3.5)


def test_set_screw_coordinates_and_flat_point(detailed):
    solid = detailed.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(6.0, abs=2e-3)
    assert box.ylen == pytest.approx(6.0, abs=2e-3)
    assert box.zmax == pytest.approx(0.0, abs=2e-3)
    assert box.zmin == pytest.approx(-8.0, abs=2e-3)
    assert _inside(solid, 0.0, 0.0, -7.95)
    assert not _inside(solid, 2.5, 0.0, -7.95)


def test_set_screw_socket_and_material_separation(detailed):
    solid = detailed.solid
    assert not _inside(solid, 0.0, 0.0, -1.0)
    assert _inside(solid, 0.0, 0.0, -4.0)
    assert _inside(solid, 1.8, 0.0, -3.0)   # corner wall
    assert _inside(solid, 2.0, 0.0, -3.0)   # flat wall / thread root region
    assert _inside(solid, 2.2, 0.0, -3.0)
    assert _inside(solid, 0.0, 0.0, -5.5)
    assert not all(_angular_scan(solid, -5.5))
    assert not _inside(solid, 3.3, 0.0, -5.5)


def test_set_screw_genuine_grooves(detailed):
    values = _angular_scan(detailed.solid, -5.5)
    assert any(values)
    assert not all(values)


def test_set_screw_step_round_trip(tmp_path: Path, detailed):
    path = tmp_path / "set_screw.step"
    export_step(detailed.solid, path)
    reimported = import_step(path)
    comparison = compare_shapes(
        detailed.solid,
        reimported,
        bounding_tolerance_mm=1e-3,
        volume_relative_tolerance=1e-5,
    )
    assert comparison["ok"], comparison["differences"]
    assert len(reimported.Solids()) == 1
    assert reimported.isValid()


def test_set_screw_preview_mesh_has_no_boundary_edges(detailed):
    assert _boundary_edges(detailed.solid) == 0


def test_set_screw_unsupported_point_rejected(catalogue):
    for point in ("cone", "dog", "cup"):
        with pytest.raises(UnsupportedComponentGeometry):
            build_detailed_set_screw(_resolved(catalogue, point=point))


def test_set_screw_unsupported_drive_rejected(resolved):
    slotted = replace(resolved, variant=replace(resolved.variant, drive="slotted"))
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_set_screw(slotted)


def test_set_screw_m6x12_isolated_failure_recorded(catalogue):
    # The longer M6 reference exceeds the current isolated helical band construction; this
    # is a bounded negative result, not a complete-fastener integration failure.
    longer = _resolved(catalogue, length=12)
    with pytest.raises((HelicalConstructionError, InvalidGeometry)):
        build_detailed_set_screw(longer)


def test_set_screw_mechanical_reference_preserved(resolved):
    mechanical = build_set_screw(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    )
    assert mechanical.solid.isValid()
    assert len(mechanical.solid.Solids()) == 1
