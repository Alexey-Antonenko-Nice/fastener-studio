"""Tests for the set screw generator."""
from __future__ import annotations
from pathlib import Path
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import SetScrewSelection,PointGeometry,DriveType,ThreadCoverage
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.set_screw import build_set_screw
from fastener_studio.geometry.errors import InconsistentGeometryDimension,UnsupportedComponentGeometry,UnsupportedThreadRepresentation
from fastener_studio.geometry.options import GeometryOptions,ThreadRepresentation
from fastener_studio.geometry.validation import validate_set_screw_geometry,validate_step_round_trip
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad
MM=parse_length_um
@pytest.fixture(scope="module")
def catalogue(): return load_catalogue(FIXTURE_DIR)
def resolved(catalogue,point="flat",d="6",p="1.0",L="12"):
 return resolve(catalogue,SetScrewSelection(point=PointGeometry(point),drive=DriveType.INTERNAL_HEX,diameter_um=MM(d),pitch_um=MM(p),length_um=MM(L),standard_preference=StandardPreference("SYNTH","9080")))
@pytest.mark.parametrize("point",["flat","cone","dog","cup"])
@pytest.mark.parametrize("rep",[ThreadRepresentation.SIMPLIFIED,ThreadRepresentation.VISUAL])
def test_set_screw_points(catalogue,point,rep):
 g=build_set_screw(resolved(catalogue,point),GeometryOptions(thread_representation=rep)); v=validate_set_screw_geometry(g,resolved(catalogue,point)); assert v["ok"],v["problems"]; assert len(g.solid.Solids())==1; assert len(g.solid.Shells())==1; assert g.solid.BoundingBox().zmin==pytest.approx(-12); assert g.solid.BoundingBox().zmax==pytest.approx(0)
def test_socket_and_point_geometry(catalogue):
 for point in ("flat","cone","dog","cup"):
  g=build_set_screw(resolved(catalogue,point)); m=g.metadata; assert m["socket_across_flats_mm"]==3.0; assert m["socket_depth_mm"]==3.5
  if point=="dog": assert m["point_axial_extent_mm"]==1.2
def test_invalid_socket_and_point(catalogue):
 r=resolved(catalogue,"flat")
 from dataclasses import replace
 def with_dim(res,key,um):
  ds=dict(res.dimensions); ds[key]=replace(ds[key],value_um=um); return replace(res,dimensions=ds)
 with pytest.raises(InconsistentGeometryDimension): build_set_screw(with_dim(r,"drive_recess_across_flats",6000))
 with pytest.raises(InconsistentGeometryDimension): build_set_screw(with_dim(r,"drive_recess_depth",12000))
def test_detailed_and_unsupported(catalogue):
 with pytest.raises(UnsupportedThreadRepresentation): GeometryOptions(thread_representation=ThreadRepresentation.DETAILED)
 from dataclasses import replace
 r=resolved(catalogue,"dog")
 r=replace(r,variant=replace(r.variant,drive=DriveType.HEXALOBULAR))
 with pytest.raises(UnsupportedComponentGeometry): build_set_screw(r)
def test_step_roundtrip(catalogue,tmp_path:Path):
 g=build_set_screw(resolved(catalogue,"cup"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL)); assert validate_step_round_trip(g.solid,tmp_path/"set.step")["ok"]


def test_cup_contact_face_and_thread_coverage(catalogue) -> None:
    import math
    g=build_set_screw(resolved(catalogue,"cup"))
    planes=[]
    for f in g.solid.Faces():
        b=f.BoundingBox()
        if f.geomType()=="PLANE" and abs(b.zmin+12.0)<1e-4 and abs(b.zmax+12.0)<1e-4:
            planes.append(f.Area())
    expected=math.pi*(4.2**2-2.1**2)/4
    assert planes and max(planes)==pytest.approx(expected,rel=1e-3)
    assert (4.2-2.1)/2 == pytest.approx(1.05)
    v=build_set_screw(resolved(catalogue,"cup"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    assert v.metadata["thread_region_start_mm"] == pytest.approx(-0.35)
    assert v.metadata["visual_groove_count"] >= 1

def test_inconsistent_cup_dimensions_are_rejected(catalogue) -> None:
    from dataclasses import replace
    r=resolved(catalogue,"cup")
    ds=dict(r.dimensions); ds["cup_depth"]=replace(ds["cup_depth"],value_um=5000); bad=replace(r,dimensions=ds)
    with pytest.raises(InconsistentGeometryDimension): build_set_screw(bad)

@pytest.mark.parametrize("point",["flat","cone","dog","cup"])
@pytest.mark.parametrize("rep",[ThreadRepresentation.SIMPLIFIED,ThreadRepresentation.VISUAL])
def test_slotted_set_screw_points(catalogue,point,rep):
 r=resolve(catalogue,SetScrewSelection(point=PointGeometry(point),drive=DriveType.SLOTTED,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("12"),standard_preference=StandardPreference("SYNTH","9081")))
 g=build_set_screw(r,GeometryOptions(thread_representation=rep)); assert len(g.solid.Solids())==1 and len(g.solid.Shells())==1; assert g.solid.Volume()>0; assert g.metadata["slot_width_mm"]==1.6; assert g.metadata["slot_depth_mm"]==1.8


def test_visual_thread_removal_matches_exact_segment_integration(catalogue) -> None:
    import math
    from fastener_studio.geometry.visual_thread import append_visual_profile_points, plan_visual_grooves
    simple=build_set_screw(resolved(catalogue,"flat"))
    visual=build_set_screw(resolved(catalogue,"flat"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    m=visual.metadata
    R=m["nominal_major_diameter_mm"]/2.0
    pitch=m["pitch_mm"]
    plan=plan_visual_grooves(m["nominal_major_diameter_mm"],pitch,m["point_base_z_mm"],m["thread_region_start_mm"])
    pts=append_visual_profile_points([],plan,R)
    removed=0.0
    for (r1,z1),(r2,z2) in zip(pts,pts[1:]):
        dz=z2-z1
        if dz<=0: continue
        removed += math.pi*dz*(R*R-(r1*r1+r1*r2+r2*r2)/3.0)
    assert simple.solid.Volume()-visual.solid.Volume() == pytest.approx(removed,rel=1e-8,abs=1e-7)
