"""Cross-family dimensional scalability tests for M1-M36."""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
import math
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (HeadedSelection,HeadGeometry,DriveType,ThreadCoverage,NutSelection,WasherSelection,SetScrewSelection,PointGeometry)
from fastener_studio.domain.metric_thread import metric_thread_dimensions
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.hex_head import build_hex_head_fastener
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.geometry.countersunk_head import build_countersunk_fastener
from fastener_studio.geometry.washer import build_plain_washer
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.set_screw import build_set_screw
from fastener_studio.geometry.options import GeometryOptions,ThreadRepresentation
from fastener_studio.geometry.validation import validate_hex_nut_geometry,validate_countersunk_geometry,validate_set_screw_geometry
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad
MM=parse_length_um
PITCH={1:.25,1.2:.25,1.4:.3,1.6:.35,1.8:.35,2:.4,2.2:.45,2.5:.45,3:.5,4:.7,5:.8,6:1,8:1.25,10:1.5,12:1.75,14:2,16:2,18:2.5,20:2.5,22:2.5,24:3,27:3,30:3.5,33:3.5,36:4}
SIZES=[1,1.2,1.4,1.6,1.8,2,2.2,2.5,3,4,5,6,8,10,12,14,16,18,20,22,24,27,30,33,36]
@pytest.fixture(scope="module")
def cat(): return load_catalogue(FIXTURE_DIR)
def scale_resolved(r,target,base=6.0):
 s=target/base
 th=replace(r.thread,diameter_um=MM(target),pitch_um=MM(PITCH[target]),threaded_length_um=(MM(target*7) if r.thread.threaded_length_um is not None else None)) if r.thread is not None else None
 dims={k:(replace(v,value_um=max(1,int(round(v.value_um*s)))) if v.value_um is not None else v) for k,v in r.dimensions.items()}
 ln=replace(r.length,nominal_um=MM(target*10),overall_um=None) if r.length is not None else None
 return replace(r,thread=th,dimensions=dims,length=ln)
def base(cat,family):
 if family=="hex": return resolve(cat,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("30"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
 if family=="socket": return resolve(cat,HeadedSelection(head=HeadGeometry.CYLINDRICAL,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9070")))
 if family=="countersunk": return resolve(cat,HeadedSelection(head=HeadGeometry.COUNTERSUNK,drive=DriveType.PHILLIPS,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9077")))
 if family=="washer": return resolve(cat,WasherSelection(geometry="flat",diameter_um=MM("6"),form="A",standard_preference=StandardPreference("SYNTH","9075")))
 if family=="nut": return resolve(cat,NutSelection(geometry="hex",diameter_um=MM("6"),pitch_um=MM("1"),standard_preference=StandardPreference("SYNTH","9076")))
 return resolve(cat,SetScrewSelection(point=PointGeometry.CUP,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("12"),standard_preference=StandardPreference("SYNTH","9080")))
def build(family,r,rep=ThreadRepresentation.SIMPLIFIED):
 opt=GeometryOptions(thread_representation=rep)
 return {"hex":build_hex_head_fastener,"socket":build_socket_head_fastener,"countersunk":build_countersunk_fastener,"washer":build_plain_washer,"nut":build_hex_nut,"set":build_set_screw}[family](r,opt) if family!="washer" else build_plain_washer(r)
def test_fractional_diameters_and_metric_scaling():
 for d in SIZES:
  assert MM(str(d))==int(round(d*1000))
  dims=metric_thread_dimensions(d,PITCH[d]); assert dims.nominal_major_diameter_mm==d; assert dims.external_design_minor_diameter_mm>0
@pytest.mark.parametrize("family",["hex","socket","countersunk","washer","nut","set"])
@pytest.mark.parametrize("target",[1,1.2,2.5,16,36])
def test_family_scalability_simplified(cat,family,target):
 r=scale_resolved(base(cat,family),target); g=build(family,r); s=g.solid
 assert len(s.Solids())==1 and len(s.Shells())==1 and s.isValid() and s.Volume()>0
 if family not in {"washer","nut"}:
  assert abs(s.BoundingBox().zmin+target*10)<0.01
@pytest.mark.parametrize("family",["hex","socket","countersunk","nut","set"])
@pytest.mark.parametrize("target",[1.2,2.5,16,36])
def test_family_scalability_visual(cat,family,target):
 r=scale_resolved(base(cat,family),target); g=build(family,r,ThreadRepresentation.VISUAL); s=g.solid
 assert len(s.Solids())==1 and len(s.Shells())==1 and s.isValid() and s.Volume()>0
 if hasattr(g,"metadata") and "visual_groove_count" in g.metadata: assert g.metadata["visual_groove_count"]>=1
def test_complexity_planner_boundaries():
 from fastener_studio.geometry.visual_thread import plan_visual_grooves,VisualThreadRegionTooShort
 p=1.0
 for periods in (10,50,100,200,400):
  plan=plan_visual_grooves(6.0,p,0.0,periods*p); assert plan.groove_count==periods
 with pytest.raises(Exception):
  plan_visual_grooves(6.0,p,0.0,401*p)
 with pytest.raises(VisualThreadRegionTooShort):
  plan_visual_grooves(6.0,p,0.0,0.4*p)
