"""Remaining internal-hex and slotted set-screw variants."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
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
from fastener_studio.geometry.helical.set_screw import build_detailed_set_screw
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
VARIANTS = (
    ("9080", "internal_hex", "flat"),
    ("9081", "slotted", "flat"),
    ("9080", "internal_hex", "cone"),
    ("9081", "slotted", "cone"),
    ("9080", "internal_hex", "dog"),
    ("9081", "slotted", "dog"),
    ("9080", "internal_hex", "cup"),
    ("9081", "slotted", "cup"),
)


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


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


@pytest.mark.parametrize("standard,drive,point", VARIANTS)
def test_set_screw_variant(catalogue, standard, drive, point, tmp_path: Path):
    resolved = resolve(
        catalogue,
        SetScrewSelection(
            point=PointGeometry(point),
            drive=DriveType(drive),
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("8"),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )
    detailed = build_detailed_set_screw(resolved)
    solid = detailed.solid
    metadata = detailed.metadata
    assert metadata["dataset_id"] == f"synth-set-screw-{standard}"
    assert metadata["point_form"] == point
    assert metadata["drive_form"] == drive
    assert metadata["overall_length_mm"] == pytest.approx(8.0)
    assert metadata["drive_end_plane_z"] == pytest.approx(0.0)
    assert metadata["working_face_z"] == pytest.approx(-8.0)
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(6.0, abs=2e-3)
    assert box.ylen == pytest.approx(6.0, abs=2e-3)
    assert box.zmin == pytest.approx(-8.0, abs=2e-3)
    assert box.zmax == pytest.approx(0.0, abs=2e-3)

    if drive == "internal_hex":
        assert not _inside(solid, 0.0, 0.0, -1.0)
        assert _inside(solid, 0.0, 0.0, -4.0)
        assert metadata["socket_width_across_flats_mm"] == pytest.approx(3.0)
        assert metadata["socket_depth_mm"] == pytest.approx(3.5)
    else:
        assert not _inside(solid, 0.0, 0.0, -1.0)
        assert _inside(solid, 0.0, 0.0, -3.0)
        assert metadata["slot_width_mm"] == pytest.approx(1.6)
        assert not _inside(solid, 2.5, 0.0, -0.5)
        assert _inside(solid, 0.0, 2.0, -0.5)

    if point == "flat":
        assert _inside(solid, 0.0, 0.0, -7.95)
        assert not _inside(solid, 2.5, 0.0, -7.95)
    elif point == "cone":
        assert _inside(solid, 0.0, 0.0, -7.95)
        assert not _inside(solid, 0.5, 0.0, -7.95)
        assert metadata["point_angle_deg"] == pytest.approx(90.0)
        assert metadata["point_base_diameter_mm"] == pytest.approx(6.0)
    elif point == "dog":
        assert _inside(solid, 0.0, 0.0, -7.95)
        assert not _inside(solid, 1.5, 0.0, -7.95)
        assert _inside(solid, 2.5, 0.0, -6.7)
        assert metadata["dog_point_excluded_from_groove_tool"] is True
    else:
        assert not _inside(solid, 0.0, 0.0, -7.95)
        assert _inside(solid, 1.5, 0.0, -7.95)
        assert not _inside(solid, 2.5, 0.0, -7.95)

    values = _angular_scan(solid, -4.5)
    assert any(values)
    assert not all(values)

    path = tmp_path / f"{standard}-{drive}-{point}.step"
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
