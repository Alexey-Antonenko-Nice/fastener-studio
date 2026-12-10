"""Tests for the isolated Detailed normal hexagonal nut integration."""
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
from fastener_studio.geometry.errors import UnsupportedComponentGeometry
from fastener_studio.geometry.helical import build_detailed_normal_hex_nut
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def nut_resolved(catalogue, diameter="6", pitch="1.0", geometry="hex"):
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


def _root_center(shape, radius, z, pitch):
    c = BRepClass3d_SolidClassifier(shape.wrapped)
    empty = []
    for i in range(720):
        th = 2 * math.pi * i / 720
        c.Perform(gp_Pnt(radius * math.cos(th), radius * math.sin(th), z), 1e-6)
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
    center = ((best[0] + (len(best) - 1) / 2) % 720) / 2
    return (center - 360 * z / pitch) % 360


def test_primary_m6_detailed_nut(catalogue):
    resolved = nut_resolved(catalogue)
    nut = build_detailed_normal_hex_nut(resolved)
    meta = nut.metadata
    assert meta["dataset_id"] == "synth-nut-9076"
    assert meta["nut_form"] == "normal"
    assert meta["thread_representation"] == "detailed"
    assert meta["non_helical"] is False
    assert meta["detailed_cavity_interval_mm"] == [0.0, meta["nut_height_mm"]]
    assert nut.solid.isValid()
    assert len(nut.solid.Solids()) == 1
    assert len(nut.solid.Shells()) == 1
    assert nut.solid.Volume() > 0
    box = nut.solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=2e-3)
    assert box.zmax == pytest.approx(meta["nut_height_mm"], abs=2e-3)
    assert box.xlen == pytest.approx(meta["width_across_flats_mm"], abs=2e-3)
    assert box.ylen == pytest.approx(meta["ideal_corner_diameter_mm"], abs=2e-3)
    assert meta["detailed_overlap_volume_mm3"] > 0
    assert nut.solid.Volume() < meta["detailed_simplified_volume_mm3"]
    assert abs(
        (meta["detailed_simplified_volume_mm3"] - nut.solid.Volume())
        - meta["detailed_removed_volume_mm3"]
    ) < 5e-3
    assert abs(meta["detailed_volume_accounting_residual_mm3"]) < 5e-3
    added = nut.solid.cut(nut.simplified.solid)
    assert added.Volume() < 1e-5
    for z in (0.05, meta["nut_height_mm"] / 2, meta["nut_height_mm"] - 0.05):
        assert not _inside(nut.solid, 0.0, 0.0, z)
    assert _root_center(
        nut.solid, meta["internal_major_diameter_mm"] / 2 - 0.04,
        meta["nut_height_mm"] / 2, meta["pitch_mm"],
    ) == pytest.approx(0.0, abs=0.5)


@pytest.mark.parametrize(
    ("diameter", "pitch"),
    [("8", "1.25"), ("3", "0.5")],
)
def test_additional_detailed_nut_references(catalogue, diameter, pitch):
    nut = build_detailed_normal_hex_nut(
        nut_resolved(catalogue, diameter, pitch)
    )
    meta = nut.metadata
    assert nut.solid.isValid()
    assert len(nut.solid.Solids()) == 1
    assert len(nut.solid.Shells()) == 1
    assert nut.solid.Volume() == pytest.approx(
        meta["detailed_simplified_volume_mm3"] - meta["detailed_overlap_volume_mm3"],
        rel=1e-4,
    )
    assert abs(meta["detailed_volume_accounting_residual_mm3"]) < 1e-2


def test_unsupported_variants_rejected(catalogue):
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_normal_hex_nut(
            replace(nut_resolved(catalogue), category=ComponentCategory.HEADED_FASTENER)
        )
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_normal_hex_nut(nut_resolved(catalogue, "6", "1.0", "thin_hex"))
    flanged = resolve(
        catalogue,
        NutSelection(
            geometry="flanged",
            diameter_um=MM("8"),
            pitch_um=MM("1.25"),
            standard_preference=StandardPreference("SYNTH", "9032"),
        ),
    )
    with pytest.raises(UnsupportedComponentGeometry):
        build_detailed_normal_hex_nut(flanged)


def test_cavity_volume_accuracy(catalogue):
    nut = build_detailed_normal_hex_nut(nut_resolved(catalogue))
    cavity = nut.metadata
    relative = abs(
        cavity["detailed_cavity_volume_mm3"] - cavity["detailed_cavity_analytical_mm3"]
    ) / cavity["detailed_cavity_analytical_mm3"]
    assert relative < 0.001


def test_step_roundtrip_and_preview(catalogue, tmp_path):
    nut = build_detailed_normal_hex_nut(nut_resolved(catalogue))
    path = tmp_path / "detailed-nut.step"
    export_step(nut.solid, path)
    reimported = import_step(path)
    assert reimported.isValid()
    assert len(reimported.Solids()) == 1
    assert len(reimported.Shells()) == 1
    assert compare_shapes(
        nut.solid,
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
