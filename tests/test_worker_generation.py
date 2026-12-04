"""Integrated worker generation tests (real CAD subprocess)."""
from __future__ import annotations
from pathlib import Path
import json, sys
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection,HeadGeometry,DriveType,ThreadCoverage,NutSelection,WasherSelection,SetScrewSelection,PointGeometry
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.cad.client import WorkerClient,WorkerOperationError,WorkerProtocolError
from fastener_studio.cad import protocol
from fastener_studio.config import Settings
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad
MM=parse_length_um
@pytest.fixture(scope="module")
def cat(): return load_catalogue(FIXTURE_DIR)
def r(cat,kind):
 if kind=="hex": return resolve(cat,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
 if kind=="socket": return resolve(cat,HeadedSelection(head=HeadGeometry.CYLINDRICAL,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9070")))
 if kind=="countersunk": return resolve(cat,HeadedSelection(head=HeadGeometry.COUNTERSUNK,drive=DriveType.PHILLIPS,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9077")))
 if kind=="washer": return resolve(cat,WasherSelection(geometry="flat",diameter_um=MM("6"),form="A",standard_preference=StandardPreference("SYNTH","9075")))
 if kind=="nut": return resolve(cat,NutSelection(geometry="hex",diameter_um=MM("6"),pitch_um=MM("1"),standard_preference=StandardPreference("SYNTH","9076")))
 return resolve(cat,SetScrewSelection(point=PointGeometry.CUP,drive=DriveType.INTERNAL_HEX,diameter_um=MM("6"),pitch_um=MM("1"),length_um=MM("12"),standard_preference=StandardPreference("SYNTH","9080")))
def client(tmp_path:Path): return WorkerClient(Settings(environment="test",job_root=tmp_path,worker_timeout_seconds=180,worker_probe_timeout_seconds=180))
def test_protocol_generation_roundtrip():
 raw=protocol.encode_request("generate_fastener",{"resolved":{},"options":{},"request_id":"r","trusted_development":True})
 op,params=protocol.decode_request(raw); assert op=="generate_fastener" and params["request_id"]=="r"
@pytest.mark.parametrize("kind",["hex","socket","countersunk","washer","nut","set"])
def test_all_family_worker_generation(cat,kind,tmp_path:Path):
 out=tmp_path/f"{kind}.step"; w=client(tmp_path); result=w.generate_fastener(r(cat,kind),request_id=f"id-{kind}",trusted_development=True,artifact_destination=out)
 assert result["family"]; assert result["request_id"]==f"id-{kind}"; assert result["measurements"]["solid_count"]==1; assert result["measurements"]["volume_mm3"]>0; assert out.is_file() and out.stat().st_size>1000; assert result["artifact"]["bytes"]==out.stat().st_size; assert result["artifact"]["sha256"]
 assert result["reimport"]["ok"]
 assert list(tmp_path.glob("fastener-studio-job-*"))==[]
@pytest.mark.parametrize("kind",["hex","socket","countersunk","nut","set"])
def test_visual_worker_generation(cat,kind,tmp_path:Path):
 out=tmp_path/f"{kind}-v.step"; w=client(tmp_path); result=w.generate_fastener(r(cat,kind),options={"thread_representation":"visual"},request_id=f"v-{kind}",trusted_development=True,artifact_destination=out)
 assert result["requested_representation"]=="visual" and result["actual_representation"]=="visual"; assert out.is_file()
def test_worker_production_rejection(cat,tmp_path:Path):
 w=client(tmp_path)
 with pytest.raises(WorkerOperationError) as e:
  w.generate_fastener(r(cat,"hex"),request_id="prod",trusted_development=False,artifact_destination=tmp_path/"never.step")
 assert e.value.code=="dataset_not_production_eligible"; assert not (tmp_path/"never.step").exists()
def test_worker_malformed_resolved_rejected(tmp_path:Path):
 w=client(tmp_path)
 with pytest.raises(WorkerOperationError) as e:
  w.run("generate_fastener",params={"resolved":{},"request_id":"bad"},artifact_destination=tmp_path/"no.step")
 assert e.value.code=="invalid_request"
def test_worker_detailed_rejected(cat,tmp_path:Path):
 w=client(tmp_path)
 with pytest.raises(WorkerOperationError) as e:
  w.generate_fastener(r(cat,"hex"),options={"thread_representation":"detailed"},request_id="detail",trusted_development=True,artifact_destination=tmp_path/"no.step")
 assert e.value.code=="unsupported_thread_representation"
def test_missing_artifact_is_rejected(tmp_path:Path):
 # Fake worker reports success with an artifact it never wrote.
 command=[sys.executable,"-c","import json,sys;sys.stdin.read();print(json.dumps({'protocol':1,'ok':True,'op':'generate_fastener','result':{'artifact':{'filename':'missing.step'}}}))"]
 w=WorkerClient(Settings(environment="test",job_root=tmp_path,worker_timeout_seconds=5,worker_probe_timeout_seconds=5),command=command)
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"x"},artifact_destination=tmp_path/"dest.step")
 assert list(tmp_path.glob("fastener-studio-job-*"))==[]
def test_invalid_artifact_filename_is_rejected(tmp_path:Path):
 command=[sys.executable,"-c","import json,sys;sys.stdin.read();print(json.dumps({'protocol':1,'ok':True,'op':'generate_fastener','result':{'artifact':{'filename':'../escape.step'}}}))"]
 w=WorkerClient(Settings(environment="test",job_root=tmp_path,worker_timeout_seconds=5,worker_probe_timeout_seconds=5),command=command)
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"x"},artifact_destination=tmp_path/"dest.step")


def test_generation_timeout_cleans_job_and_artifact_destination(tmp_path:Path):
    import time
    command=[sys.executable,"-c","import sys,time;sys.stdin.read();time.sleep(60)"]
    w=WorkerClient(Settings(environment="test",job_root=tmp_path,worker_timeout_seconds=1.0,worker_probe_timeout_seconds=1.0),command=command)
    from fastener_studio.cad.client import WorkerTimeout
    with pytest.raises(WorkerTimeout): w.run("generate_fastener",params={"resolved":{},"request_id":"t"},artifact_destination=tmp_path/"never.step")
    assert not (tmp_path/"never.step").exists(); assert list(tmp_path.glob("fastener-studio-job-*"))==[]

def test_worker_output_matches_direct_service(cat,tmp_path:Path):
    from fastener_studio.geometry.generation import GenerationPolicy,generate_fastener
    from fastener_studio.geometry.options import GeometryOptions
    for kind in ("hex","socket","countersunk","washer","nut","set"):
        direct=generate_fastener(r(cat,kind),GeometryOptions(),GenerationPolicy.DEVELOPMENT)
        w=client(tmp_path); worker=w.generate_fastener(r(cat,kind),request_id=f"cmp-{kind}",trusted_development=True,artifact_destination=tmp_path/f"cmp-{kind}.step")
        assert worker["measurements"]["volume_mm3"]==pytest.approx(direct.measurements["volume_mm3"],rel=1e-9)
        assert worker["measurements"]["solid_count"]==1 and worker["measurements"]["shell_count"]==1


def test_artifact_destination_overwrite_is_rejected(cat,tmp_path:Path):
    out=tmp_path/"existing.step"; out.write_text("keep",encoding="utf-8")
    w=client(tmp_path)
    with pytest.raises(WorkerProtocolError):
        w.generate_fastener(r(cat,"hex"),request_id="overwrite",trusted_development=True,artifact_destination=out)
    assert out.read_text(encoding="utf-8")=="keep"
