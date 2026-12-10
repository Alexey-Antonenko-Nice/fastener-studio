"""Tests for the Detailed smooth flanged nut integration."""
from __future__ import annotations

import math
from dataclasses import replace

import pytest
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN

from fastener_studio.cad.tessellation import build_preview
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import ComponentCategory, NutSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import compare_shapes, export_step, import_step, sha256_file
from fastener_studio.geometry.errors import InvalidGeometry, UnsupportedComponentGeometry
from fastener_studio.geometry.helical import (
    build_detailed_hex_nut,
    build_detailed_normal_hex_nut,
    build_detailed_smooth_flanged_nut,
    build_detailed_thin_hex_nut,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def flanged_resolved(catalogue, diameter="6", pitch="1.0", standard="9094"):
    return resolve(
        catalogue,
        NutSelection(
            geometry="flanged",
            diameter_um=MM(diameter),
            pitch_um=MM(pitch),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )


def plain_resolved(catalogue, diameter="6", pitch="1.0", geometry="hex"):
    return resolve(
        catalogue,
        NutSelection(
            geometry=geometry,
            diameter_um=MM(diameter),
            pitch_um=MM(pitch),
            standard_preference=StandardPreference("SYNTH", "9076"),
        ),
    )


def _inside(shape, x, y, z):
    c = BRepClass3d_SolidClassifier(shape.wrapped)
    c.Perform(gp_Pnt(x, y, z), 1e-6)
    return c.State() == TopAbs_IN


def _root_center(shape, R, z, pitch):
    c = BRepClass3d_SolidClassifier(shape.wrapped)
    empty = []
    for i in range(720):
        th = 2 * math.pi * i / 720
        c.Perform(gp_Pnt((R - 0.04) * math.cos(th), (R - 0.04) * math.sin(th), z), 1e-6)
        if c.State() != TopAbs_IN:
            empty.append(i)
    runs = []
    run = [empty[0]]
    for v in empty[1:]:
        if v == run[-1] + 1:
            run.append(v)
        else:
            runs.append(run); run = [v]
    runs.append(run)
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == 719:
        runs[0] = [x - 720 for x in runs[-1]] + runs[0]; runs.pop()
    best = max(runs, key=len)
    return (((best[0] + (len(best) - 1) / 2) % 720) / 2 - 360 * z / pitch) % 360


def test_primary_m6_smooth_flanged(catalogue):
    nut = build_detailed_smooth_flanged_nut(flanged_resolved(catalogue))
    meta = nut.metadata
    assert meta["dataset_id"] == "synth-flange-nut-9094"
    assert meta["nut_form"] == "flanged"
    assert meta["generator"] == "detailed_smooth_flanged_nut"
    assert meta["thread_representation"] == "detailed"
    assert meta["detailed_cavity_interval_mm"] == [0.0, 8.0]
    assert nut.solid.isValid()
    assert len(nut.solid.Solids()) == 1
    assert len(nut.solid.Shells()) == 1
    box = nut.solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=2e-3)
    assert box.zmax == pytest.approx(8.0, abs=2e-3)
    assert box.xlen == pytest.approx(14.5, abs=2e-3)
    assert box.ylen == pytest.approx(14.5, abs=2e-3)
    assert box.xlen == pytest.approx(meta["flange_diameter_mm"], abs=2e-3)
    assert nut.solid.Volume() < meta["detailed_simplified_volume_mm3"]
    added = nut.solid.cut(nut.simplified.solid)
    assert added.Volume() < 1e-5
    for z in (0.05, 4.0, 7.95):
        assert not _inside(nut.solid, 0.0, 0.0, z)
    assert _root_center(
        nut.solid,
        meta["internal_major_diameter_mm"] / 2 - 0.04,
        meta["nut_height_mm"] / 2,
        meta["pitch_mm"],
    ) == pytest.approx(0.0, abs=0.5)


def test_m4_additional_flanged(catalogue):
    nut = build_detailed_smooth_flanged_nut(
        flanged_resolved(catalogue, "4", "0.7")
    )
    meta = nut.metadata
    assert meta["nut_form"] == "flanged"
    assert nut.solid.isValid()
    assert len(nut.solid.Solids()) == 1
    assert len(nut.solid.Shells()) == 1
    assert nut.solid.Volume() == pytest.approx(
        meta["detailed_simplified_volume_mm3"] - meta["detailed_overlap_volume_mm3"],
        rel=1e-4,
    )


def test_m8_flanged_additional_failure_is_explicit(catalogue):
    with pytest.raises(InvalidGeometry):
        build_detailed_smooth_flanged_nut(
            flanged_resolved(catalogue, "8", "1.25", standard="9032")
        )


def test_dispatch_and_unsupported_variants(catalogue):
    flanged = flanged_resolved(catalogue)
    normal = plain_resolved(catalogue)
    thin = plain_resolved(catalogue, geometry="thin_hex")
    assert build_detailed_hex_nut(flanged).metadata["nut_form"] == "flanged"
    assert build_detailed_hex_nut(normal).metadata["nut_form"] == "normal"
    assert build_detailed_hex_nut(thin).metadata["nut_form"] == "thin"
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_normal_hex_nut(flanged)
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_thin_hex_nut(flanged)
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_smooth_flanged_nut(normal)
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_smooth_flanged_nut(replace(flanged, category=ComponentCategory.HEADED_FASTENER))


def test_flange_envelope_and_cavity_accuracy(catalogue):
    nut = build_detailed_smooth_flanged_nut(flanged_resolved(catalogue))
    meta = nut.metadata
    assert meta["flange_diameter_mm"] == pytest.approx(14.5)
    assert meta["flange_thickness_mm"] == pytest.approx(1.2)
    assert meta["flange_upper_angle_deg"] == pytest.approx(20.0)
    relative = abs(meta["detailed_cavity_volume_mm3"] - meta["detailed_cavity_analytical_mm3"]) / meta["detailed_cavity_analytical_mm3"]
    assert relative < 0.001


def test_step_roundtrip_and_preview(catalogue, tmp_path):
    nut = build_detailed_smooth_flanged_nut(flanged_resolved(catalogue))
    path = tmp_path / "flanged.step"
    export_step(nut.solid, path)
    reimported = import_step(path)
    assert reimported.isValid()
    assert len(reimported.Solids()) == 1
    assert len(reimported.Shells()) == 1
    assert compare_shapes(nut.solid, reimported, bounding_tolerance_mm=1e-3, volume_relative_tolerance=1e-5)["ok"]
    data, preview = build_preview(path, source_sha256=sha256_file(path), source_bytes=path.stat().st_size, linear=0.02, angular=0.2, crease=30)
    assert preview["validation"]["ok"], preview["validation"]["problems"]
    assert preview["validation"]["boundary_edge_count"] == 0
    assert preview["validation"]["nonmanifold_edge_count"] == 0
    assert preview["validation"]["inconsistent_winding_edge_count"] == 0
    assert preview["validation"]["degenerate_triangle_count"] == 0
    assert len(data) == 16 + 24 * preview["vertex_count"] + 12 * preview["triangle_count"]


def test_normal_and_thin_regression(catalogue):
    expected = {
        ("6", "1.0", "hex"): (314.996679, 35),
        ("8", "1.25", "hex"): (676.144534, 35),
        ("3", "0.5", "hex"): (47.566969, 34),
        ("6", "1.0", "thin_hex"): (187.686325, 31),
        ("3", "0.5", "thin_hex"): (35.289122, 32),
    }
    for (d, p, geometry), (volume, faces) in expected.items():
        nut = build_detailed_hex_nut(plain_resolved(catalogue, d, p, geometry))
        assert nut.solid.Volume() == pytest.approx(volume, rel=1e-5)
        assert len(nut.solid.Faces()) == faces
