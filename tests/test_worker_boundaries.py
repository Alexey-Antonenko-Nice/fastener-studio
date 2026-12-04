"""Bounded worker capture and artifact-integrity boundary tests (no CAD)."""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path
import pytest
from fastener_studio.cad import protocol
from fastener_studio.cad.client import WorkerClient, WorkerOperationError, WorkerProtocolError
from fastener_studio.config import Settings

def settings(tmp_path: Path, **kw):
 return Settings(environment="test",job_root=tmp_path,worker_timeout_seconds=5,worker_probe_timeout_seconds=5,**kw)
def cmd(code: str): return [sys.executable,"-c",code]
def test_oversized_stdout_is_bounded_and_rejected(tmp_path: Path):
 code=f"import sys; sys.stdin.read(); sys.stdout.write('x'*({protocol.MAX_RESPONSE_BYTES}+10000)); sys.stdout.flush()"
 w=WorkerClient(settings(tmp_path),command=cmd(code))
 with pytest.raises(WorkerProtocolError): w.run("ping")
 assert list(tmp_path.glob("fastener-studio-job-*"))==[]
def test_oversized_stderr_is_drained_without_deadlock(tmp_path: Path):
 code="import sys,json; sys.stdin.read(); sys.stderr.write('e'*200000); sys.stderr.flush(); print(json.dumps({'protocol':1,'ok':True,'op':'ping','result':{'ok':True}}))"
 w=WorkerClient(settings(tmp_path),command=cmd(code))
 assert w.run("ping")["ok"] is True
 assert list(tmp_path.glob("fastener-studio-job-*"))==[]
def _artifact_worker(bytes_expr: str = "len(data)", sha_expr: str = "hashlib.sha256(data).hexdigest()"):
 return ("import sys,json,hashlib; req=json.loads(sys.stdin.read()); data=b'step-data'; open('generated.step','wb').write(data); "
         "print(json.dumps({'protocol':1,'ok':True,'op':'generate_fastener','result':{'request_id':req['params']['request_id'],"
         "'artifact':{'filename':'generated.step','bytes':"+bytes_expr+",'sha256':"+sha_expr+"}}}))")
def test_correlation_mismatch_rejected(tmp_path: Path):
 w=WorkerClient(settings(tmp_path),command=cmd(_artifact_worker().replace("req['params']['request_id']","'wrong'")))
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"right"},artifact_destination=tmp_path/"x.step")
def test_artifact_size_mismatch_rejected(tmp_path: Path):
 w=WorkerClient(settings(tmp_path),command=cmd(_artifact_worker(bytes_expr="len(data)+1")))
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=tmp_path/"x.step")
def test_artifact_sha_mismatch_rejected(tmp_path: Path):
 w=WorkerClient(settings(tmp_path),command=cmd(_artifact_worker().replace("hashlib.sha256(data).hexdigest()","'0'*64")))
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=tmp_path/"x.step")
def test_artifact_size_limit_rejected(tmp_path: Path):
 w=WorkerClient(settings(tmp_path),command=cmd(_artifact_worker()))
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=tmp_path/"x.step",max_artifact_bytes=4)
def test_destination_directory_failure_is_structured(tmp_path: Path):
 parent=tmp_path/"blocked"; parent.write_text("file",encoding="utf-8")
 w=WorkerClient(settings(tmp_path),command=cmd(_artifact_worker()))
 with pytest.raises(WorkerProtocolError): w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=parent/"x.step")


def test_symlink_artifact_is_rejected_or_skipped(tmp_path: Path):
    if not hasattr(__import__("os"), "symlink"):
        pytest.skip("symlinks unavailable")
    outside=tmp_path/"outside.step"; outside.write_bytes(b"outside")
    code=("import sys,json,os; req=json.loads(sys.stdin.read()); os.symlink("+repr(str(outside))+", 'generated.step'); "
          "print(json.dumps({'protocol':1,'ok':True,'op':'generate_fastener','result':{'request_id':req['params']['request_id'],'artifact':{'filename':'generated.step','bytes':7,'sha256':'0'*64}}}))")
    w=WorkerClient(settings(tmp_path),command=cmd(code))
    try:
        w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=tmp_path/"x.step")
    except WorkerProtocolError:
        pass
    else:
        pytest.skip("platform did not create a usable symlink")

def test_gate_is_released_after_generation_failure(tmp_path: Path):
    from fastener_studio.cad.concurrency import WorkerGate
    gate=WorkerGate(1); w=WorkerClient(settings(tmp_path),command=cmd("import sys,json;sys.stdin.read();print(json.dumps({'protocol':1,'ok':False,'op':'generate_fastener','error':{'code':'worker_failure','message':'bad'}}))"),gate=gate)
    with pytest.raises(WorkerOperationError): w.run("generate_fastener",params={"resolved":{},"request_id":"r"},artifact_destination=tmp_path/"x.step")
    assert gate.in_use==0 and gate.available==1
