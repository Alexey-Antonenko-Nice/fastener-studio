"""Countersunk remaining drive forms with genuine full helical threads."""
from __future__ import annotations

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
from fastener_studio.geometry.countersunk_head import build_countersunk_fastener
from fastener_studio.geometry.errors import UnsupportedComponentGeometry
from fastener_studio.geometry.helical.countersunk_bolt import (
    build_detailed_countersunk_screw,
)
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
DRIVES = ("slotted", "phillips", "pozidriv", "hexalobular")
DEPTHS = {"slotted": 1.8, "phillips": 1.8, "pozidriv": 1.8, "hexalobular": 2.2}


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def _resolved(catalogue, drive, length=20, coverage="full"):
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("countersunk"),
            drive=DriveType(drive),
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM(str(length)),
            thread_coverage=ThreadCoverage(coverage),
            standard_preference=StandardPreference("SYNTH", "9077"),
        ),
    )


def _inside(shape, x, y, z):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    classifier.Perform(gp_Pnt(x, y, z), 1e-5)
    return classifier.State() == TopAbs_IN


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


@pytest.mark.parametrize("drive", DRIVES)
def test_countersunk_drive_reference(catalogue, drive, tmp_path: Path):
    resolved = _resolved(catalogue, drive)
    detailed = build_detailed_countersunk_screw(resolved)
    solid = detailed.solid
    metadata = detailed.metadata
    assert metadata["drive_form"] == drive
    assert metadata["overall_length_mm"] == pytest.approx(20.0)
    assert metadata["nominal_body_length_mm"] == pytest.approx(15.8)
    assert metadata["helical_construction_interval_z"] == pytest.approx([-20.0, -4.2])
    assert metadata["drive_recess_depth_mm"] == pytest.approx(DEPTHS[drive])
    assert metadata["socket_bottom_z_mm"] == pytest.approx(-DEPTHS[drive])
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.ylen == pytest.approx(12.0, abs=2e-3)
    assert box.zmin == pytest.approx(-20.0, abs=2e-3)
    assert box.zmax == pytest.approx(0.0, abs=2e-3)
    if drive == "slotted":
        assert 0.0 < box.xlen <= 12.0 + 2e-3
    else:
        assert box.xlen == pytest.approx(12.0, abs=2e-3)

    simplified = build_countersunk_fastener(
        resolved, GeometryOptions(ThreadRepresentation.SIMPLIFIED)
    )
    visual = build_countersunk_fastener(
        resolved, GeometryOptions(ThreadRepresentation.VISUAL)
    )
    head_box = cq.Solid.makeBox(20, 20, 4.2, cq.Vector(-10, -10, -4.2))
    head = solid.intersect(head_box).Volume()
    head_simplified = simplified.solid.intersect(head_box).Volume()
    head_visual = visual.solid.intersect(head_box).Volume()
    assert head == pytest.approx(head_simplified, abs=1e-5)
    assert head == pytest.approx(head_visual, abs=1e-5)
    assert any(face.geomType() == "CONE" for face in simplified.solid.Faces())

    assert not _inside(solid, 0.0, 0.0, -1.0)
    assert _inside(solid, 0.0, 0.0, -2.6)
    assert _inside(solid, 4.5, 0.0, -2.0)
    assert _inside(solid, 0.0, 0.0, -4.3)
    assert _inside(solid, 0.0, 0.0, -10.0)

    path = tmp_path / f"{drive}.step"
    export_step(solid, path)
    reimported = import_step(path)
    comparison = compare_shapes(
        solid,
        reimported,
        bounding_tolerance_mm=1e-3,
        volume_relative_tolerance=1e-5,
    )
    assert comparison["ok"], comparison["differences"]
    assert len(reimported.Solids()) == 1
    assert _boundary_edges(solid) == 0


def test_slotted_intended_lateral_opening(catalogue):
    detailed = build_detailed_countersunk_screw(_resolved(catalogue, "slotted"))
    solid = detailed.solid
    assert not _inside(solid, 5.0, 0.0, -0.5)
    assert not _inside(solid, -5.0, 0.0, -0.5)
    assert _inside(solid, 0.0, 3.0, -0.5)


def test_pozidriv_secondary_features_preserved(catalogue):
    phillips = build_detailed_countersunk_screw(_resolved(catalogue, "phillips"))
    pozidriv = build_detailed_countersunk_screw(_resolved(catalogue, "pozidriv"))
    assert len(pozidriv.solid.Faces()) > len(phillips.solid.Faces())
    assert pozidriv.solid.Volume() < phillips.solid.Volume()


def test_hexalobular_profile_preserved(catalogue):
    detailed = build_detailed_countersunk_screw(_resolved(catalogue, "hexalobular"))
    assert len(detailed.solid.Faces()) >= 90
    assert detailed.solid.isValid()


def test_countersunk_drive_partial_rejected(catalogue):
    partial = _resolved(catalogue, "slotted", length=20, coverage="partial")
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_countersunk_screw(partial)
