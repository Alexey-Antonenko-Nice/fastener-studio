"""Cylindrical-head hex socket screws with genuine full helical threads."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
import cadquery as cq
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    ThreadCoverage,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um as MM
from fastener_studio.export.step import compare_shapes, export_step, import_step
from fastener_studio.geometry.errors import UnsupportedComponentGeometry
from fastener_studio.geometry.helical.socket_bolt import build_detailed_socket_screw
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def _resolved(catalogue, length=20, coverage="full"):
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("cylindrical"),
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM(str(length)),
            thread_coverage=ThreadCoverage(coverage),
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )


@pytest.fixture(scope="module")
def resolved(catalogue):
    return _resolved(catalogue)


@pytest.fixture(scope="module")
def detailed(resolved):
    return build_detailed_socket_screw(resolved)


@pytest.fixture(scope="module")
def simplified(resolved):
    return build_socket_head_fastener(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    )


@pytest.fixture(scope="module")
def visual(resolved):
    return build_socket_head_fastener(
        resolved, GeometryOptions(ThreadRepresentation.VISUAL)
    )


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


def test_socket_reference_dimensions(detailed):
    metadata = detailed.metadata
    assert metadata["dataset_id"] == "synth-socket-9070"
    assert metadata["dataset_revision"] == "2026-12-02.1"
    assert metadata["standard"] == "SYNTH 9070:2026"
    assert metadata["diameter_mm"] == pytest.approx(6.0)
    assert metadata["pitch_mm"] == pytest.approx(1.0)
    assert metadata["length_mm"] == pytest.approx(20.0)
    assert metadata["head_diameter_mm"] == pytest.approx(10.0)
    assert metadata["head_height_mm"] == pytest.approx(6.0)
    assert metadata["socket_width_across_flats_mm"] == pytest.approx(5.0)
    assert metadata["socket_depth_mm"] == pytest.approx(3.0)
    assert metadata["socket_bottom_z_mm"] == pytest.approx(3.0)
    assert metadata["overall_length_mm"] == pytest.approx(26.0)


def test_socket_geometry_and_envelope(detailed):
    solid = detailed.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(10.0, abs=2e-3)
    assert box.ylen == pytest.approx(10.0, abs=2e-3)
    assert box.zmin == pytest.approx(-20.0, abs=2e-3)
    assert box.zmax == pytest.approx(6.0, abs=2e-3)


def test_head_and_socket_region_preserved(detailed, simplified, visual):
    box = cq.Solid.makeBox(20, 20, 7, cq.Vector(-10, -10, 0))
    detailed_head = detailed.solid.intersect(box).Volume()
    simplified_head = simplified.solid.intersect(box).Volume()
    visual_head = visual.solid.intersect(box).Volume()
    assert detailed_head == pytest.approx(simplified_head, rel=1e-9)
    assert detailed_head == pytest.approx(visual_head, rel=1e-9)
    assert detailed_head > 0


def test_socket_cavity_and_material_below(detailed):
    solid = detailed.solid
    assert not _inside(solid, 0.0, 0.0, 4.5)   # inside intended socket
    assert not _inside(solid, 0.0, 0.0, 3.2)   # above planar socket bottom
    assert _inside(solid, 0.0, 0.0, 2.9)       # material below recess
    assert _inside(solid, 3.0, 0.0, 4.0)       # head wall outside socket
    assert not _inside(solid, 5.2, 0.0, 4.0)   # outside head
    assert _inside(solid, 0.0, 0.0, -10.0)     # threaded core


def test_genuine_thread_grooves(detailed):
    values = _angular_scan(detailed.solid, -10.0)
    assert any(values)
    assert not all(values)


def test_socket_step_round_trip(tmp_path: Path, detailed):
    path = tmp_path / "socket.step"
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


def test_socket_preview_mesh_has_no_boundary_edges(detailed):
    assert _boundary_edges(detailed.solid) == 0


def test_partial_socket_rejected(catalogue):
    partial = _resolved(catalogue, length=30, coverage="partial")
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_socket_screw(partial)

def test_unsupported_countersunk_rejected(catalogue):
    countersunk = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("countersunk"),
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage("full"),
            standard_preference=StandardPreference("SYNTH", "9077"),
        ),
    )
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_socket_screw(countersunk)
