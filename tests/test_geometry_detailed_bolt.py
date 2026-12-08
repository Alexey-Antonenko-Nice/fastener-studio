"""Complete M6 hex-head bolt with genuine helical threads."""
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
from fastener_studio.geometry.helical.complete_bolt import (
    build_detailed_hex_head_fastener,
)
from fastener_studio.geometry.hex_head import build_hex_head_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


@pytest.fixture(scope="module")
def resolved(catalogue):
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("hex"),
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage("full"),
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )


@pytest.fixture(scope="module")
def detailed(resolved):
    return build_detailed_hex_head_fastener(resolved)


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


def _inside_center(values, step_deg):
    # One contiguous interior arc is expected for a single-start thread.
    count = len(values)
    starts = [
        index
        for index in range(count)
        if values[index] and not values[(index - 1) % count]
    ]
    assert len(starts) == 1
    start = starts[0]
    length = 0
    while values[(start + length) % count]:
        length += 1
    return ((start + length / 2.0) * step_deg) % 360.0


def test_reference_dataset_and_dimensions(detailed):
    metadata = detailed.metadata
    assert metadata["dataset_id"] == "synth-hex-9060"
    assert metadata["dataset_revision"] == "2026-11-27.1"
    assert metadata["standard"] == "SYNTH 9060:2026"
    assert metadata["diameter_mm"] == pytest.approx(6.0)
    assert metadata["pitch_mm"] == pytest.approx(1.0)
    assert metadata["length_mm"] == pytest.approx(20.0)
    assert metadata["across_flats_mm"] == pytest.approx(10.0)
    assert metadata["head_height_mm"] == pytest.approx(4.0)
    assert metadata["bearing_face_diameter_mm"] == pytest.approx(8.7)
    assert metadata["bearing_face_height_mm"] == pytest.approx(0.5)
    assert metadata["end_chamfer_length_mm"] == pytest.approx(0.8)
    assert metadata["end_chamfer_angle_deg"] == pytest.approx(40.0)
    assert metadata["transition_radius_mm"] == pytest.approx(0.25)


def test_complete_geometry_and_envelope(detailed):
    solid = detailed.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(10.0, abs=2e-3)
    assert box.ylen == pytest.approx(10.0 / 0.8660254037844386, abs=2e-3)
    assert box.zmin == pytest.approx(-20.0, abs=2e-3)
    assert box.zmax == pytest.approx(4.0, abs=2e-3)
    assert solid.Volume() > 0


def test_head_and_bearing_are_preserved(detailed, simplified, visual):
    box = cq.Solid.makeBox(30, 30, 4, cq.Vector(-15, -15, 0))
    head_detailed = detailed.solid.intersect(box).Volume()
    head_simplified = simplified.solid.intersect(box).Volume()
    head_visual = visual.solid.intersect(box).Volume()
    assert head_detailed == pytest.approx(head_simplified, rel=1e-9)
    assert head_detailed == pytest.approx(head_visual, rel=1e-9)
    assert head_detailed > 0


def test_material_occupancy_and_genuine_grooves(tmp_path: Path, detailed):
    solid = detailed.solid
    assert _inside(solid, 0.0, 0.0, -10.0)       # core on axis
    assert _inside(solid, 0.0, 0.0, 2.0)         # head
    assert _inside(solid, 4.0, 0.0, 0.2)         # bearing disk
    assert not _inside(solid, 4.5, 0.0, 0.2)     # outside bearing
    assert _inside(solid, 0.0, 0.0, -19.95)      # core at tip
    assert not _inside(solid, 2.9, 0.0, -19.95)  # chamfer removed material

    # At r=2.7, strictly between root (2.3866) and major (3.0), both material
    # and groove exterior must occur. This distinguishes a thread from a smooth
    # nominal-diameter cylinder.
    native = _angular_scan(solid, -10.0)
    assert any(native)
    assert not all(native)

    # The angular phase advances 45 degrees for 0.125 mm of axial travel.
    centers = [
        _inside_center(_angular_scan(solid, z), 5.0) for z in (-10.0, -9.875, -9.75)
    ]
    for first, second in zip(centers, centers[1:]):
        assert ((second - first) % 360.0) == pytest.approx(45.0, abs=5.0)

    # The same checks on STEP-reimported geometry.
    path = tmp_path / "occupancy.step"
    export_step(solid, path)
    reimported = import_step(path)
    step_values = _angular_scan(reimported, -10.0)
    assert any(step_values) and not all(step_values)
    step_centers = [
        _inside_center(_angular_scan(reimported, z), 5.0)
        for z in (-10.0, -9.875, -9.75)
    ]
    for first, second in zip(step_centers, step_centers[1:]):
        assert ((second - first) % 360.0) == pytest.approx(45.0, abs=5.0)
    assert step_centers == pytest.approx(centers)

    # Negative control: a smooth nominal-diameter cylinder has no exterior
    # angular sample at r=2.7.
    cylinder = cq.Solid.makeCylinder(3.0, 20.0, cq.Vector(0.0, 0.0, -20.0))
    assert all(_angular_scan(cylinder, -10.0))
    assert not any(not value for value in _angular_scan(cylinder, -10.0))


def test_underhead_stub_is_internal(detailed):
    # Stub occupies Z=-0.35..-0.25 and radius root..body. It must remain inside
    # the 3.0 mm body envelope, so no external shoulder exists below the
    # resolved transition start at Z=-0.25.
    for z in (-0.35, -0.30, -0.25):
        values = [
            _inside(
                detailed.solid,
                3.01 * math.cos(math.radians(deg)),
                3.01 * math.sin(math.radians(deg)),
                z,
            )
            for deg in range(0, 360, 15)
        ]
        assert not any(values), z
    assert _inside(detailed.solid, 0.0, 0.0, -0.30)
    assert _inside(detailed.solid, 2.45, 0.0, -0.30)


def test_end_chamfer_volume_reconciliation(detailed):
    metadata = detailed.metadata
    isolated = metadata["helical_volume_mm3"]
    removed = metadata["end_chamfer_intentional_removal_mm3"]
    assert removed == pytest.approx(1.7441158224, abs=1e-6)
    assert metadata["end_chamfer_rejected_fragment_mm3"] == 0.0
    assert removed < isolated
    assert isolated - removed == pytest.approx(452.587653, abs=1e-6)


def test_detailed_volume_is_between_core_and_cylinder(detailed, simplified, visual):
    assert detailed.solid.Volume() < visual.solid.Volume() < simplified.solid.Volume()
    assert detailed.solid.Volume() == pytest.approx(786.398, abs=0.5)


def test_step_round_trip(tmp_path: Path, detailed):
    path = tmp_path / "M6x20-hex-detailed.step"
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


def test_partial_coverage_is_rejected(catalogue):
    partial = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry("hex"),
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("30"),
            thread_coverage=ThreadCoverage("partial"),
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_hex_head_fastener(partial)
