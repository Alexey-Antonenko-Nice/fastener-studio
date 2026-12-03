"""Tests for the countersunk screw generator."""

from __future__ import annotations
from dataclasses import replace
from pathlib import Path
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection, HeadGeometry, DriveType, ThreadCoverage
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.countersunk_head import build_countersunk_fastener
from fastener_studio.geometry.errors import InconsistentGeometryDimension, UnsupportedComponentGeometry, UnsupportedThreadRepresentation
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import inner_section_extents, validate_countersunk_geometry, validate_step_round_trip
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um

@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)

def resolved(catalogue, drive="slotted", d="6", p="1.0", length="20", coverage="full"):
    return resolve(catalogue, HeadedSelection(head=HeadGeometry.COUNTERSUNK, drive=DriveType(drive), diameter_um=MM(d), pitch_um=MM(p), length_um=MM(length), thread_coverage=ThreadCoverage(coverage), standard_preference=StandardPreference("SYNTH","9077")))

def with_dim(res, key, um):
    dims=dict(res.dimensions); dims[key]=replace(dims[key],value_um=um); return replace(res,dimensions=dims)

@pytest.mark.parametrize("drive",["slotted","phillips","pozidriv","internal_hex","hexalobular"])
@pytest.mark.parametrize("rep",[ThreadRepresentation.SIMPLIFIED,ThreadRepresentation.VISUAL])
def test_countersunk_drives(catalogue, drive, rep):
    r=resolved(catalogue,drive)
    g=build_countersunk_fastener(r,GeometryOptions(thread_representation=rep))
    report=validate_countersunk_geometry(g,r)
    assert report["ok"], report["problems"]
    b=g.solid.BoundingBox()
    assert b.zmin==pytest.approx(-20.0,abs=1e-6)
    assert b.zmax==pytest.approx(0.0,abs=1e-6)
    assert b.ylen==pytest.approx(12.0,abs=1e-6)
    if drive == "slotted":
        assert b.xlen <= 12.0 + 1e-6
    else:
        assert b.xlen==pytest.approx(12.0,abs=1e-6)
    assert g.metadata["body_length_mm"]==pytest.approx(15.8)

def test_drive_geometry(catalogue):
    slot=build_countersunk_fastener(resolved(catalogue,"slotted"))
    assert not slot.solid.isInside(__import__("cadquery").Vector(0,0,-0.1))
    assert slot.metadata["drive_slot_width_mm"] == pytest.approx(1.6)
    assert slot.metadata["drive_slot_length_mm"] >= slot.metadata["head_diameter_mm"]
    cross=build_countersunk_fastener(resolved(catalogue,"phillips"))
    section=inner_section_extents(cross.solid,-0.1)
    assert section is not None
    assert section["xlen"]==pytest.approx(8.0,abs=0.25)
    assert section["ylen"]==pytest.approx(8.0,abs=0.25)
    hexnut=build_countersunk_fastener(resolved(catalogue,"internal_hex"))
    section=inner_section_extents(hexnut.solid,-0.9)
    assert section is not None
    assert section["xlen"]==pytest.approx(4.0,abs=0.05)
    assert section["ylen"]==pytest.approx(4.0*2/3**0.5,abs=0.05)

    pozi=build_countersunk_fastener(resolved(catalogue,"pozidriv"))
    ps=inner_section_extents(pozi.solid,-0.1)
    assert ps is not None and ps["xlen"]>=ps["ylen"]
    tx=build_countersunk_fastener(resolved(catalogue,"hexalobular"))
    ts=inner_section_extents(tx.solid,-0.9)
    assert ts is not None
    assert 4.6 <= ts["xlen"] <= 5.2

def test_partial_thread_and_visual(catalogue):
    r=resolved(catalogue,"slotted",length="20",coverage="partial")
    g=build_countersunk_fastener(r,GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    assert g.metadata["visual_groove_count"]>0
    assert g.metadata["thread_coverage"]=="partial"
    assert validate_countersunk_geometry(g,r)["ok"]

def test_invalid_countersunk_dimensions(catalogue):
    r=resolved(catalogue)
    with pytest.raises(InconsistentGeometryDimension):
        build_countersunk_fastener(with_dim(r,"head_diameter",4000))
    with pytest.raises(InconsistentGeometryDimension):
        build_countersunk_fastener(with_dim(r,"head_height",20000))
    with pytest.raises(InconsistentGeometryDimension):
        build_countersunk_fastener(with_dim(r,"drive_recess_depth",5000))
    with pytest.raises(UnsupportedComponentGeometry):
        build_countersunk_fastener(resolve(catalogue,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060"))))

def test_detailed_rejected(catalogue):
    with pytest.raises(UnsupportedThreadRepresentation):
        GeometryOptions(thread_representation=ThreadRepresentation.DETAILED)

def test_step_roundtrip(catalogue,tmp_path:Path):
    g=build_countersunk_fastener(resolved(catalogue,"internal_hex"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    assert validate_step_round_trip(g.solid,tmp_path/"cs.step")["ok"]


def test_countersunk_seating_compatibility(catalogue) -> None:
    import cadquery as cq
    for drive in ("slotted","phillips","internal_hex"):
        r=resolved(catalogue,drive)
        g=build_countersunk_fastener(r)
        from fastener_studio.geometry.external_body import revolve_points
        block=cq.Workplane("XY").circle(15).extrude(20).translate((0,0,-20)).val()
        meta=g.metadata
        cavity=revolve_points([(0.0,0.0),(meta["head_diameter_mm"]/2+0.2,0.0),(meta["head_diameter_mm"]/2+0.2,-meta["rim_height_mm"]),(meta["junction_diameter_mm"]/2+0.15,-meta["head_height_mm"]),(meta["nominal_major_diameter_mm"]/2+0.5,-meta["head_height_mm"]),(meta["nominal_major_diameter_mm"]/2+0.5,-20.0),(0.0,-20.0)]).val()
        workpiece=block.cut(cavity)
        interference=abs(g.solid.intersect(workpiece).Volume())
        assert interference < 1e-4


def test_transition_has_no_annular_bead(catalogue) -> None:
    from fastener_studio.geometry.validation import slice_extents
    r=resolved(catalogue,"phillips")
    g=build_countersunk_fastener(r)
    k=g.metadata["head_height_mm"]
    for z in (k-0.05,k+0.05,k+0.2):
        section=slice_extents(g.solid,-z)
        assert section is not None
        assert section["xlen"] <= g.metadata["head_diameter_mm"] + 0.02
        assert section["ylen"] <= g.metadata["head_diameter_mm"] + 0.02

def test_countersunk_solid_topology_and_step_representation(catalogue,tmp_path:Path) -> None:
    from OCP.BRepCheck import BRepCheck_Analyzer
    from fastener_studio.export.step import export_step
    from fastener_studio.geometry.validation import inner_section_extents
    g=build_countersunk_fastener(resolved(catalogue,"pozidriv"))
    assert g.solid.ShapeType() == "Solid"
    assert len(g.solid.Solids()) == 1
    assert len(g.solid.Shells()) == 1
    assert BRepCheck_Analyzer(g.solid.wrapped).IsValid()
    p=tmp_path/"solid.step"; export_step(g.solid,p)
    text=p.read_text(encoding="utf-8",errors="ignore")
    assert "MANIFOLD_SOLID_BREP" in text
    assert "CLOSED_SHELL" in text
