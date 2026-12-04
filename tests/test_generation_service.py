"""Unified generation-service dispatch and result contract tests."""
from __future__ import annotations
from pathlib import Path
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (HeadedSelection,HeadGeometry,DriveType,ThreadCoverage,NutSelection,WasherSelection,SetScrewSelection,PointGeometry)
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.generation import GenerationPolicy, generate_fastener
from fastener_studio.geometry.errors import UnsupportedComponentGeometry
from fastener_studio.geometry.options import GeometryOptions,ThreadRepresentation
from fastener_studio.geometry.validation import validate_step_round_trip
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad
MM=parse_length_um
@pytest.fixture(scope="module")
def catalogue(): return load_catalogue(FIXTURE_DIR)
def resolved(catalogue,kind):
 if kind=="hex": return resolve(catalogue,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
 if kind=="socket": return resolve(catalogue,HeadedSelection(head=HeadGeometry.CYLINDRICAL,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9070")))
 if kind=="countersunk": return resolve(catalogue,HeadedSelection(head=HeadGeometry.COUNTERSUNK,drive=DriveType.PHILLIPS,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9077")))
 if kind=="washer": return resolve(catalogue,WasherSelection(geometry="flat",diameter_um=MM("6"),form="A",standard_preference=StandardPreference("SYNTH","9075")))
 if kind=="nut": return resolve(catalogue,NutSelection(geometry="hex",diameter_um=MM("6"),pitch_um=MM("1"),standard_preference=StandardPreference("SYNTH","9076")))
 return resolve(catalogue,SetScrewSelection(point=PointGeometry.CUP,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("12"),standard_preference=StandardPreference("SYNTH","9080")))
@pytest.mark.parametrize(("kind","family"),[("hex","hex_head"),("socket","socket_head"),("countersunk","countersunk"),("washer","washer"),("nut","hex_nut"),("set","set_screw")])
def test_dispatch_and_result_contract(catalogue,kind,family):
 r=resolved(catalogue,kind); result=generate_fastener(r,GeometryOptions(thread_representation=ThreadRepresentation.SIMPLIFIED),GenerationPolicy.DEVELOPMENT)
 assert result.family==family; assert result.category==r.category.value; assert result.dataset_id==r.standard.dataset_id; assert result.dataset_revision==r.standard.dataset_revision; assert result.standard_designation==r.standard.designation; assert result.production_supported is False
 assert result.measurements["solid_count"]==1 and result.measurements["shell_count"]==1 and result.measurements["free_edge_count"]==0; assert result.measurements["volume_mm3"]>0; assert result.validation["common"]["ok"] and result.validation["family"]["ok"]
 assert result.resolved_identity["dataset_id"]==r.standard.dataset_id
@pytest.mark.parametrize("kind",["hex","socket","countersunk","nut","set"])
def test_visual_dispatch(catalogue,kind):
 r=resolved(catalogue,kind); result=generate_fastener(r,GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),GenerationPolicy.DEVELOPMENT); assert result.requested_representation=="visual"; assert result.actual_representation=="visual"; assert result.validation["common"]["ok"]
def test_washer_representation_is_not_applicable(catalogue):
 result=generate_fastener(resolved(catalogue,"washer"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),GenerationPolicy.DEVELOPMENT); assert result.actual_representation=="not_applicable"; assert result.metadata["thread_representation"]=="not_applicable"
def test_production_rejection_before_cad(catalogue,monkeypatch):
 import fastener_studio.geometry.generation as generation
 called=[]
 r=resolved(catalogue,"hex")
 monkeypatch.setitem(generation._FAMILY_BUILDERS,("headed_fastener","hex"),("bad",lambda *a: called.append(True),lambda *a: {"ok":True}))
 with pytest.raises(DatasetNotProductionEligible): generate_fastener(r,GeometryOptions(),GenerationPolicy.PRODUCTION)
 assert called==[]
def test_unsupported_head_rejection(catalogue):
 from dataclasses import replace
 r=resolved(catalogue,"countersunk"); r=replace(r,variant=replace(r.variant,head=HeadGeometry.RAISED_COUNTERSUNK.value))
 with pytest.raises(UnsupportedComponentGeometry): generate_fastener(r,GeometryOptions(),GenerationPolicy.DEVELOPMENT)
def test_detailed_rejected_before_generation(catalogue):
 with pytest.raises(Exception): GeometryOptions(thread_representation=ThreadRepresentation.DETAILED)
def test_step_export_compatibility(catalogue,tmp_path:Path):
 result=generate_fastener(resolved(catalogue,"socket"),GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),GenerationPolicy.DEVELOPMENT)
 report=validate_step_round_trip(result.solid,tmp_path/"unified.step"); assert report["ok"]


def test_single_solid_normalization_and_multisolid_rejection():
    import cadquery as cq
    from fastener_studio.geometry.generation import _one_solid
    from fastener_studio.geometry.errors import InvalidGeometry
    one=cq.Compound.makeCompound([cq.Solid.makeBox(1,1,1)])
    assert _one_solid(one).ShapeType()=="Solid"
    two=cq.Compound.makeCompound([cq.Solid.makeBox(1,1,1),cq.Solid.makeBox(1,1,1).translate((2,0,0))])
    with pytest.raises(InvalidGeometry): _one_solid(two)

def test_surface_only_is_rejected():
    import cadquery as cq
    from fastener_studio.geometry.generation import _one_solid
    from fastener_studio.geometry.errors import InvalidGeometry
    with pytest.raises(InvalidGeometry): _one_solid(cq.Face.makePlane(2,2))

def test_common_validation_rejects_open_shell():
    import cadquery as cq
    from fastener_studio.geometry.generation import _common_validation
    face=cq.Face.makePlane(2,2)
    report=_common_validation(face)
    assert report["ok"] is False


def test_stray_topology_is_rejected_even_with_one_solid():
    import cadquery as cq
    from fastener_studio.geometry.generation import _one_solid
    from fastener_studio.geometry.errors import InvalidGeometry
    box=cq.Solid.makeBox(1,1,1)
    face=cq.Face.makePlane(0.5,0.5).translate(cq.Vector(3,0,0))
    edge=cq.Edge.makeLine(cq.Vector(3,0,0),cq.Vector(4,0,0))
    wire=cq.Wire.makeCircle(0.5,cq.Vector(3,0,0),cq.Vector(0,0,1))
    shell=box.translate((3,0,0)).Shells()[0]
    for stray in (face,edge,wire,shell):
        compound=cq.Compound.makeCompound([box,stray])
        with pytest.raises(InvalidGeometry): _one_solid(compound)
    clean=cq.Compound.makeCompound([box])
    assert _one_solid(clean).ShapeType()=="Solid"

def test_unknown_policy_is_rejected(catalogue):
    from fastener_studio.geometry.errors import UnsupportedComponentGeometry
    with pytest.raises(UnsupportedComponentGeometry): generate_fastener(resolved(catalogue,"hex"),GeometryOptions(),"not-a-policy")


@pytest.mark.parametrize("kind",["hex","socket","countersunk","washer","nut","set"])
def test_step_export_all_families(catalogue,kind,tmp_path:Path):
    result=generate_fastener(resolved(catalogue,kind),GeometryOptions(),GenerationPolicy.DEVELOPMENT)
    assert validate_step_round_trip(result.solid,tmp_path/f"{kind}.step")["ok"]
    assert result.measurements["solid_count"]==1 and result.measurements["shell_count"]==1

def test_incompatible_classifications_are_rejected(catalogue):
    from dataclasses import replace
    from fastener_studio.domain.classification import ComponentCategory
    from fastener_studio.geometry.errors import UnsupportedComponentGeometry
    # low_cylindrical is not supported by the accepted socket generator and must be rejected.
    r=resolved(catalogue,"socket"); low=replace(r,variant=replace(r.variant,head=HeadGeometry.LOW_CYLINDRICAL.value))
    with pytest.raises(UnsupportedComponentGeometry): generate_fastener(low,GeometryOptions(),GenerationPolicy.DEVELOPMENT)
    # Countersunk with an external-hex drive is unsupported by the current builder.
    r=resolved(catalogue,"countersunk"); bad=replace(r,variant=replace(r.variant,drive=DriveType.EXTERNAL_HEX.value))
    with pytest.raises(UnsupportedComponentGeometry): generate_fastener(bad,GeometryOptions(),GenerationPolicy.DEVELOPMENT)
    # A headed category without a head classification is unsupported.
    r=resolved(catalogue,"washer"); bad=replace(r,category=ComponentCategory.HEADED_FASTENER)
    with pytest.raises(UnsupportedComponentGeometry): generate_fastener(bad,GeometryOptions(),GenerationPolicy.DEVELOPMENT)


def test_production_is_default_policy(catalogue):
    from fastener_studio.domain.errors import DatasetNotProductionEligible
    with pytest.raises(DatasetNotProductionEligible):
        generate_fastener(resolved(catalogue,"hex"))
