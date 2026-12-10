"""Real-kernel tests for the reusable isolated internal helical generator."""
from __future__ import annotations

import math

import cadquery as cq
import pytest
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.gp import gp_Pnt

from fastener_studio.cad.tessellation import build_preview
from fastener_studio.export.step import compare_shapes, export_step, import_step, sha256_file
from fastener_studio.geometry.helical import (
    CylindricalInternalSpecimenParameters,
    InternalConstructionParameters,
    InternalThreadParameters,
    build_internal_cavity,
    build_threaded_cylinder,
    resolve_internal_profile,
)

pytestmark = pytest.mark.cad

REFERENCES = [
    (6.0, 1.0, 3.0, 10.0),
    (6.0, 1.0, 5.0, 10.0),
    (6.0, 1.0, 5.5, 10.0),
    (6.0, 1.0, 8.0, 10.0),
    (3.0, 0.5, 3.0, 5.0),
    (8.0, 1.25, 6.25, 14.0),
    (10.0, 1.5, 9.0, 16.0),
]


def _inside(shape, x: float, y: float, z: float) -> bool:
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    classifier.Perform(gp_Pnt(x, y, z), 1e-6)
    return classifier.State() == TopAbs_IN


def _root_center_at_z(shape, profile, z: float) -> float:
    R = profile.major_radius_mm
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    empty = []
    for i in range(720):
        theta = 2.0 * math.pi * i / 720.0
        classifier.Perform(
            gp_Pnt((R - 0.04) * math.cos(theta), (R - 0.04) * math.sin(theta), z),
            1e-6,
        )
        if classifier.State() != TopAbs_IN:
            empty.append(i)
    runs = []
    run = [empty[0]]
    for value in empty[1:]:
        if value == run[-1] + 1:
            run.append(value)
        else:
            runs.append(run)
            run = [value]
    runs.append(run)
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == 719:
        runs[0] = [x - 720 for x in runs[-1]] + runs[0]
        runs.pop()
    best = max(runs, key=len)
    return ((best[0] + (len(best) - 1) / 2.0) % 720.0) / 2.0


def _root_center_angle_deg(shape, profile, reference: float) -> float:
    center = _root_center_at_z(shape, profile, reference + 0.05)
    return (center - 360.0 * 0.05 / profile.pitch_mm) % 360.0


def test_primary_cavity_tool():
    params = InternalThreadParameters(6.0, 1.0, 5.0)
    profile = resolve_internal_profile(params)
    result = build_internal_cavity(params)
    solid = result.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    assert len(solid.Faces()) > 4
    box = solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=2e-3)
    assert box.zmax == pytest.approx(5.0, abs=2e-3)
    assert box.xlen == pytest.approx(6.0, abs=2e-3)
    assert solid.Volume() == pytest.approx(profile.expected_cavity_volume_mm3, rel=1e-3)
    assert result.diagnostics.phase_correction_deg == pytest.approx(135.0)


def test_primary_specimen_open_bore_and_volume():
    params = CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0)
    result = build_threaded_cylinder(params)
    solid = result.solid
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=2e-3)
    assert box.zmax == pytest.approx(5.0, abs=2e-3)
    assert box.xlen == pytest.approx(10.0, abs=2e-3)
    assert solid.Volume() == pytest.approx(
        result.diagnostics.expected_material_volume_mm3, rel=1e-3
    )
    for z in (0.05, 2.5, 4.95):
        assert not _inside(solid, 0.0, 0.0, z)
    assert not _inside(solid, 5.2, 0.0, 2.5)


@pytest.mark.parametrize("d,p,length,outer", REFERENCES)
def test_all_seven_reference_specimens(d, p, length, outer):
    result = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(d, p, length, outer)
    )
    assert result.solid.isValid()
    assert len(result.solid.Solids()) == 1
    assert len(result.solid.Shells()) == 1
    assert result.solid.Volume() == pytest.approx(
        result.diagnostics.expected_material_volume_mm3, rel=1e-3
    )
    box = result.solid.BoundingBox()
    assert box.zmax - box.zmin == pytest.approx(length, abs=2e-3)
    assert box.xlen == pytest.approx(outer, abs=2e-3)


def test_canonical_root_phase_primary():
    params = CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0)
    result = build_threaded_cylinder(params)
    assert _root_center_angle_deg(result.solid, result.diagnostics.profile, 0.0) == (
        pytest.approx(0.0, abs=0.5)
    )
    c0 = _root_center_at_z(result.solid, result.diagnostics.profile, 0.05)
    c1 = _root_center_at_z(result.solid, result.diagnostics.profile, 0.55)
    assert (c1 - c0) % 360.0 == pytest.approx(180.0, abs=1.0)


def test_overlength_phase_invariance():
    base = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0),
        InternalConstructionParameters(overlength_mm=1.0),
    )
    alt = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0),
        InternalConstructionParameters(overlength_mm=0.5),
    )
    assert _root_center_angle_deg(base.solid, base.diagnostics.profile, 0.0) == (
        pytest.approx(0.0, abs=0.5)
    )
    assert _root_center_angle_deg(alt.solid, alt.diagnostics.profile, 0.0) == (
        pytest.approx(0.0, abs=0.5)
    )
    assert abs(base.solid.Volume() - alt.solid.Volume()) / base.solid.Volume() < 5e-3
    assert len(base.solid.Faces()) == len(alt.solid.Faces())


def test_translated_axial_reference():
    base = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0)
    )
    shifted = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0, 10.0)
    )
    box = shifted.solid.BoundingBox()
    assert box.zmin == pytest.approx(10.0, abs=2e-3)
    assert box.zmax == pytest.approx(15.0, abs=2e-3)
    assert shifted.solid.Volume() == pytest.approx(base.solid.Volume(), rel=1e-6)
    assert _root_center_angle_deg(shifted.solid, shifted.diagnostics.profile, 10.0) == (
        pytest.approx(0.0, abs=0.5)
    )


def test_fractional_pitch_specimen():
    params = CylindricalInternalSpecimenParameters(6.0, 1.0, 5.5, 10.0)
    result = build_threaded_cylinder(params)
    box = result.solid.BoundingBox()
    assert box.zmax - box.zmin == pytest.approx(5.5, abs=2e-3)
    assert result.solid.Volume() == pytest.approx(
        result.diagnostics.expected_material_volume_mm3, rel=1e-3
    )
    assert _root_center_angle_deg(result.solid, result.diagnostics.profile, 0.0) == (
        pytest.approx(0.0, abs=0.5)
    )


def test_step_roundtrip_and_preview(tmp_path):
    result = build_threaded_cylinder(
        CylindricalInternalSpecimenParameters(6.0, 1.0, 5.0, 10.0)
    )
    path = tmp_path / "internal.step"
    export_step(result.solid, path)
    reimported = import_step(path)
    assert reimported.isValid()
    assert len(reimported.Solids()) == 1
    assert len(reimported.Shells()) == 1
    assert compare_shapes(
        result.solid,
        reimported,
        bounding_tolerance_mm=1e-3,
        volume_relative_tolerance=1e-5,
    )["ok"]
    data, meta = build_preview(
        path,
        source_sha256=sha256_file(path),
        source_bytes=path.stat().st_size,
        linear=0.02,
        angular=0.2,
        crease=30,
    )
    validation = meta["validation"]
    assert validation["ok"], validation["problems"]
    assert validation["boundary_edge_count"] == 0
    assert validation["nonmanifold_edge_count"] == 0
    assert validation["inconsistent_winding_edge_count"] == 0
    assert validation["degenerate_triangle_count"] == 0
    assert len(data) == 16 + 24 * meta["vertex_count"] + 12 * meta["triangle_count"]


def test_smooth_bore_negative_control_has_no_helical_phase():
    blank = cq.Solid.makeCylinder(5.0, 5.0, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    smooth = blank.cut(
        cq.Solid.makeCylinder(4.917468245269452 / 2.0, 5.0, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    )
    radius = 2.7
    for z in (0.5, 2.5, 4.5):
        for i in range(72):
            theta = 2.0 * math.pi * i / 72.0
            assert _inside(
                smooth,
                radius * math.cos(theta),
                radius * math.sin(theta),
                z,
            )
