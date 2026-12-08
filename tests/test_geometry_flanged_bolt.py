"""Smooth flanged hex-head bolts with genuine full helical threads."""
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
from fastener_studio.geometry.helical.flanged_bolt import (
    build_detailed_flanged_hex_head_fastener,
)
from fastener_studio.geometry.hex_head import build_hex_head_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def _resolved(catalogue, diameter, pitch, length, coverage="full"):
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("flanged_hex"),
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM(str(diameter)),
            pitch_um=MM(str(pitch)),
            length_um=MM(str(length)),
            thread_coverage=ThreadCoverage(coverage),
            standard_preference=StandardPreference("SYNTH", "9090"),
        ),
    )


@pytest.fixture(scope="module")
def resolved(catalogue):
    return _resolved(catalogue, 6, 1, 20)


@pytest.fixture(scope="module")
def detailed(resolved):
    return build_detailed_flanged_hex_head_fastener(resolved)


@pytest.fixture(scope="module")
def simplified(resolved):
    return build_hex_head_fastener(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    )


@pytest.fixture(scope="module")
def visual(resolved):
    return build_hex_head_fastener(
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


def test_flanged_reference_dimensions(detailed):
    metadata = detailed.metadata
    assert metadata["dataset_id"] == "synth-flange-hex-9090"
    assert metadata["dataset_revision"] == "2026-12-05.4"
    assert metadata["standard"] == "SYNTH 9090:2026"
    assert metadata["diameter_mm"] == pytest.approx(6.0)
    assert metadata["pitch_mm"] == pytest.approx(1.0)
    assert metadata["length_mm"] == pytest.approx(20.0)
    assert metadata["across_flats_mm"] == pytest.approx(10.0)
    assert metadata["head_height_mm"] == pytest.approx(6.5)
    assert metadata["flange_diameter_mm"] == pytest.approx(13.0)
    assert metadata["flange_thickness_mm"] == pytest.approx(1.2)
    assert metadata["flange_upper_angle_deg"] == pytest.approx(20.0)
    assert metadata["bearing_plane_z"] == 0.0
    assert metadata["overall_length_mm"] == pytest.approx(26.5)


def test_flanged_geometry_and_envelope(detailed):
    solid = detailed.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(13.0, abs=2e-3)
    assert box.ylen == pytest.approx(13.0, abs=2e-3)
    assert box.zmin == pytest.approx(-20.0, abs=2e-3)
    assert box.zmax == pytest.approx(6.5, abs=2e-3)
    assert solid.Volume() > 0


def test_flange_and_head_region_preserved(detailed, simplified, visual):
    box = cq.Solid.makeBox(30, 30, 10, cq.Vector(-15, -15, 0))
    detailed_head = detailed.solid.intersect(box).Volume()
    simplified_head = simplified.solid.intersect(box).Volume()
    visual_head = visual.solid.intersect(box).Volume()
    assert detailed_head == pytest.approx(simplified_head, rel=1e-9)
    assert detailed_head == pytest.approx(visual_head, rel=1e-9)
    assert detailed_head > 0


def test_flanged_occupancy_and_genuine_grooves(detailed):
    solid = detailed.solid
    assert _inside(solid, 0.0, 0.0, -10.0)
    assert _inside(solid, 0.0, 0.0, 3.0)
    assert _inside(solid, 5.0, 0.0, 0.4)        # flange
    assert not _inside(solid, 6.8, 0.0, 0.4)    # outside flange
    assert _inside(solid, 0.0, 0.0, -19.95)     # tip core
    assert not _inside(solid, 2.9, 0.0, -19.95)
    values = _angular_scan(solid, -10.0)
    assert any(values) and not all(values)


def test_flanged_step_round_trip(tmp_path: Path, detailed):
    path = tmp_path / "flanged.step"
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


def test_flanged_preview_mesh_has_no_boundary_edges(detailed):
    assert _boundary_edges(detailed.solid) == 0


def test_additional_m8_flanged(catalogue):
    resolved_m8 = _resolved(catalogue, 8, 1.25, 20)
    result = build_detailed_flanged_hex_head_fastener(resolved_m8)
    assert result.metadata["flange_diameter_mm"] == pytest.approx(17.5)
    assert result.metadata["head_height_mm"] == pytest.approx(8.0)
    assert result.solid.isValid()
    assert len(result.solid.Solids()) == 1
    box = result.solid.BoundingBox()
    assert box.xlen == pytest.approx(17.5, abs=2e-3)
    assert box.zmin == pytest.approx(-20.0, abs=2e-3)
    assert box.zmax == pytest.approx(8.0, abs=2e-3)
    assert _boundary_edges(result.solid) == 0


def test_partial_flange_rejected(catalogue):
    partial = _resolved(catalogue, 6, 1, 25, "partial")
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_flanged_hex_head_fastener(partial)
