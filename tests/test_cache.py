"""Artifact cache identity, lifecycle and storage-bound tests (no CAD)."""
from __future__ import annotations
import hashlib, json, threading, time
from dataclasses import replace
from pathlib import Path
import pytest
from fastener_studio.cad.cache import (ArtifactResult, CacheBusy, CacheCapacityError, CacheService, InvalidCachePolicy, cache_identity, CACHE_KEY_SCHEMA_VERSION)
from fastener_studio.cad.client import WorkerTimeout
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection,HeadGeometry,DriveType,ThreadCoverage
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

@pytest.fixture(scope="module")
def cat(): return load_catalogue(FIXTURE_DIR)

class FakeClient:
    def __init__(self, data: bytes = b"STEPDATA", fail: Exception | None = None, delay: float = 0):
        self.calls=0; self.data=data; self.fail=fail; self.delay=delay
    def generate_fastener(self, resolved, options, request_id, trusted_development, artifact_destination, max_artifact_bytes=None):
        self.calls+=1
        if self.delay: time.sleep(self.delay)
        if self.fail is not None:
            error,self.fail=self.fail,None
            raise error
        Path(artifact_destination).write_bytes(self.data)
        return {"request_id":request_id,"artifact":{"filename":"generated.step","bytes":len(self.data),"sha256":hashlib.sha256(self.data).hexdigest()},"actual_representation":options["thread_representation"],"resolved_identity":{"dataset_id":resolved.standard.dataset_id},"geometry_metadata":{"generator":"fake"},"measurements":{"volume_mm3":1.0,"solid_count":1},"validation":{"ok":True}}

def make_resolved(cat): return resolve(cat,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=parse_length_um("6"),pitch_um=parse_length_um("1"),length_um=parse_length_um("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
def svc(tmp_path:Path,client=None,**kw):
 kw.setdefault("cache_max_bytes",100_000_000); kw.setdefault("cache_max_entries",100)
 s=Settings(environment="test",cache_root=tmp_path,**kw)
 return CacheService(s,client=client or FakeClient())
def test_identity_is_order_stable(cat):
 r=make_resolved(cat); r2=replace(r,dimensions=dict(reversed(list(r.dimensions.items()))),selection=dict(reversed(list(r.selection.items()))))
 assert cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]==cache_identity(r2,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]
def test_identity_changes(cat):
 r=make_resolved(cat); base=cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]
 assert base != cache_identity(r,{"thread_representation":"visual"},GenerationPolicy.DEVELOPMENT)[0]
 r2=replace(r,standard=replace(r.standard,dataset_revision="2099-01-01.1")); assert base != cache_identity(r2,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]
 assert base != cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT,generator_compatibility="x")[0]
 assert base != cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT,exporter_compatibility="x")[0]
 assert base != cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.PRODUCTION)[0]
def test_volatile_metadata_does_not_change_identity(cat):
 r=make_resolved(cat); a=cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]; b=cache_identity(replace(r,warnings=("different",)),{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]; assert a==b
def test_production_rejected_before_lookup_and_worker(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f)
 with pytest.raises(DatasetNotProductionEligible): s.get_or_generate(make_resolved(cat),{},GenerationPolicy.PRODUCTION)
 assert f.calls==0
def test_unknown_policy(cat,tmp_path):
 with pytest.raises(InvalidCachePolicy): svc(tmp_path).get_or_generate(make_resolved(cat),{},"nope")
def test_hit_and_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat)
 first=s.get_or_generate(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT); assert not first.hit and f.calls==1; first.close()
 second=s.get_or_generate(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT); assert second.hit and f.calls==1 and second.artifact.sha256==first.artifact.sha256; second.close()
 assert not list((tmp_path/"development").glob(".staging-*"))
def test_development_cannot_satisfy_production(cat,tmp_path):
 r=replace(make_resolved(cat),production_supported=True); f=FakeClient(); s=svc(tmp_path,f)
 dev=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); dev.close()
 prod=s.get_or_generate(r,{},GenerationPolicy.PRODUCTION); assert not prod.hit and f.calls==2; prod.close()
def test_corrupt_artifact_and_manifest_are_misses(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); path=a.path; a.close(); path.write_bytes(b"corrupt")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()
 manifest=path.parent/"manifest.json"; manifest.write_text("{bad",encoding="utf-8")
 c=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not c.hit and f.calls==3; c.close()
def test_missing_artifact_is_a_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); a.path.unlink(); a.close()
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()
def test_concurrent_identical_requests_use_one_worker(cat,tmp_path):
 f=FakeClient(delay=.2); s=svc(tmp_path,f, cache_wait_seconds=5); r=make_resolved(cat); out=[]
 def run():
  x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); out.append(x); x.close()
 threads=[threading.Thread(target=run) for _ in range(2)]
 for t in threads: t.start()
 for t in threads: t.join()
 assert f.calls==1 and len(out)==2
def test_failed_generation_releases_coordination(cat,tmp_path):
 f=FakeClient(fail=RuntimeError("boom")); s=svc(tmp_path,f); r=make_resolved(cat)
 with pytest.raises(RuntimeError): s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
 x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not x.hit and f.calls==2; x.close()
def test_timeout_releases_coordination(cat,tmp_path):
 f=FakeClient(fail=WorkerTimeout(1)); s=svc(tmp_path,f); r=make_resolved(cat)
 with pytest.raises(WorkerTimeout): s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
 x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not x.hit; x.close()
def test_capacity_and_active_protection(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f,cache_max_entries=1); r=make_resolved(cat); r2=replace(r,thread=replace(r.thread,pitch_um=parse_length_um("1.25")))
 a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
 with pytest.raises(CacheCapacityError): s.get_or_generate(r2,{},GenerationPolicy.DEVELOPMENT)
 a.close(); b=s.get_or_generate(r2,{},GenerationPolicy.DEVELOPMENT); assert not b.hit; b.close()
def test_unrelated_files_survive(cat,tmp_path):
 keep=tmp_path/"keep.txt"; keep.write_text("keep",encoding="utf-8"); s=svc(tmp_path); r=make_resolved(cat); x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); x.close(); assert keep.read_text(encoding="utf-8")=="keep"
def test_stale_staging_is_cleaned(cat,tmp_path,monkeypatch):
 s=svc(tmp_path); stage=tmp_path/"development"/".staging-old"; stage.mkdir(parents=True); (stage/"junk").write_text("x"); old=time.time()-7200; import os; os.utime(stage,(old,old)); s._maintenance(); assert not stage.exists()


def test_expired_entry_is_removed_on_lookup(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f,cache_retention_days=1); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); manifest=a.path.parent/"manifest.json"; a.close()
 data=json.loads(manifest.read_text(encoding="utf-8")); data["created_at"]="2000-01-01T00:00:00+00:00"; manifest.write_text(json.dumps(data),encoding="utf-8")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()

def test_two_service_instances_publish_one_valid_entry(cat,tmp_path):
 f1=FakeClient(delay=.15); f2=FakeClient(delay=.15); s1=svc(tmp_path,f1); s2=svc(tmp_path,f2); r=make_resolved(cat); out=[]
 def run(s):
  x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); out.append(x); x.close()
 threads=[threading.Thread(target=run,args=(s1,)),threading.Thread(target=run,args=(s2,))]
 for t in threads: t.start()
 for t in threads: t.join()
 entries=[p for p in (tmp_path/"development").rglob("artifact.step")]; assert len(entries)==1 and len(out)==2

def test_artifact_size_limit_is_enforced(cat,tmp_path,monkeypatch):
 import fastener_studio.cad.cache as cache
 monkeypatch.setattr(cache.protocol,"MAX_STEP_ARTIFACT_BYTES",10)
 f=FakeClient(data=b"x"*11); s=svc(tmp_path,f); r=make_resolved(cat)
 with pytest.raises(cache.CacheStorageError): s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
 assert not list((tmp_path/"development").glob(".staging-*"))


def test_unsupported_manifest_version_is_a_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); manifest=a.path.parent/"manifest.json"; a.close()
 data=json.loads(manifest.read_text(encoding="utf-8")); data["manifest_version"]="999"; manifest.write_text(json.dumps(data),encoding="utf-8")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()

def test_cache_artifact_symlink_is_rejected(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); path=a.path; outside=tmp_path/"outside.step"; outside.write_bytes(b"outside"); a.close()
 try:
  path.unlink(); path.symlink_to(outside)
 except (OSError, NotImplementedError):
  pytest.skip("symlinks unavailable")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()


def test_failed_publication_cleans_stage(cat,tmp_path,monkeypatch):
 import fastener_studio.cad.cache as cache
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat)
 def fail(stage,entry): raise cache.CacheStorageError("publish failed")
 monkeypatch.setattr(s,"_publish",fail)
 with pytest.raises(cache.CacheStorageError): s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
 assert f.calls==1; assert not list((tmp_path/"development").glob(".staging-*"))

def test_cache_wait_timeout_is_structured(cat,tmp_path):
 f=FakeClient(delay=.3); s=svc(tmp_path,f,cache_wait_seconds=.05); r=make_resolved(cat); errors=[]
 def run():
  try: s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT)
  except Exception as e: errors.append(e)
 first=threading.Thread(target=run); first.start(); time.sleep(.05); second=threading.Thread(target=run); second.start()
 first.join(); second.join()
 assert any(isinstance(e,CacheBusy) for e in errors)


def test_quarantine_retention_is_bounded(cat,tmp_path):
 import fastener_studio.cad.cache as cache
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat)
 q=tmp_path/".corrupt"; q.mkdir()
 for i in range(cache.MAX_QUARANTINE_ENTRIES + 5):
  d=q/f"x{i}"; d.mkdir(); (d/"artifact.step").write_bytes(b"x")
 s._maintenance()
 assert len([p for p in q.iterdir() if p.is_dir()]) <= cache.MAX_QUARANTINE_ENTRIES

def test_storage_report_separates_logical_and_side_areas(cat,tmp_path):
 import fastener_studio.cad.cache as cache
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); a.close()
 report=s.storage_report(); assert report["completed_entries"]==1 and report["completed_bytes"]>0
 q=tmp_path/".corrupt"; q.mkdir(); (q/"junk").mkdir(); (q/"junk"/"artifact.step").write_bytes(b"x")
 stage=tmp_path/"development"/".staging-x"; stage.mkdir(); (stage/"artifact.step").write_bytes(b"x")
 report=s.storage_report(); assert report["quarantine_entries"]>=1 and report["staging_entries"]>=1
 assert report["completed_entries"]==1

def test_double_close_is_safe_and_eviction_resumes(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f,cache_max_entries=1); r=make_resolved(cat); r2=replace(r,thread=replace(r.thread,pitch_um=parse_length_um("1.25")))
 a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); a.close(); a.close()
 b=s.get_or_generate(r2,{},GenerationPolicy.DEVELOPMENT); b.close()

def test_lease_is_not_lost_when_result_construction_fails(cat,tmp_path,monkeypatch):
 import fastener_studio.cad.cache as cache
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); key=cache.cache_identity(r,{},GenerationPolicy.DEVELOPMENT)[0]
 a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); a.close()
 manifest=json.loads((a.path.parent/"manifest.json").read_text(encoding="utf-8"))
 class Bad: 
  def __init__(self,*a,**k): raise RuntimeError("construct failed")
 monkeypatch.setattr(cache,"ArtifactResult",Bad)
 with pytest.raises(RuntimeError): s._result_from_entry(key,"development",manifest,a.path.parent,hit=True,lookup_ms=0,generation_ms=None)
 assert cache._active_count(tmp_path,key)==0

def test_capacity_is_enforced_for_concurrent_different_keys(cat,tmp_path):
 f=FakeClient(delay=.05); s=svc(tmp_path,f,cache_max_entries=2,cache_wait_seconds=5); base=make_resolved(cat)
 keys=[replace(base,thread=replace(base.thread,pitch_um=parse_length_um(str(p)))) for p in ("1","1.25","1.5")]
 errors=[]
 def run(r):
  try:
   x=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); x.close()
  except Exception as e: errors.append(e)
 threads=[threading.Thread(target=run,args=(r,)) for r in keys]
 for t in threads: t.start()
 for t in threads: t.join()
 entries=list(s._iter_entries()); assert len(entries)<=2
 assert any(isinstance(e,cache.CacheCapacityError) for e in errors) or len(entries)<=2

def test_manifest_modified_input_identity_is_a_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); p=a.path.parent/"manifest.json"; a.close()
 data=json.loads(p.read_text(encoding="utf-8")); next(iter(data["input_identity"]["dimensions"].values()))["value_um"]=1; p.write_text(json.dumps(data),encoding="utf-8")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()

def test_nonfinite_manifest_is_a_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); p=a.path.parent/"manifest.json"; a.close()
 text=p.read_text(encoding="utf-8").replace('"volume_mm3": 1.0','"volume_mm3": NaN'); p.write_text(text,encoding="utf-8")
 b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit and f.calls==2; b.close()


def test_lookup_holds_lease_lock_against_eviction(cat,tmp_path,monkeypatch):
 import fastener_studio.cad.cache as cache
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat); key=cache.cache_identity(r,{},GenerationPolicy.DEVELOPMENT)[0]
 a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); entry=a.path.parent; a.close()
 started=threading.Event(); release=threading.Event(); original=s._load_manifest
 def slow(entry,key,ns,resolved,options):
  started.set(); release.wait(2); return original(entry,key,ns,resolved,options)
 monkeypatch.setattr(s,"_load_manifest",slow); result=[]
 def lookup(): result.append(s._lookup(key,"development",r,cache._normalise_options({}),acquire=True))
 t=threading.Thread(target=lookup); t.start(); assert started.wait(1)
 removed=[]; remover=threading.Thread(target=lambda: removed.append(cache._try_remove_inactive(tmp_path,key,entry))); remover.start(); time.sleep(.05)
 assert entry.exists(); release.set(); t.join(); remover.join(); assert result and result[0] is not None; assert removed==[False]
 s._result_from_entry(key,"development",result[0][0],entry,hit=True,lookup_ms=0,generation_ms=None,lease_acquired=True).close()

def test_kernel_compatibility_uses_installed_metadata():
 from importlib import metadata
 import fastener_studio.cad.cache as cache
 assert cache.KERNEL_COMPATIBILITY == f"cadquery-{metadata.version('cadquery')}/ocp-{metadata.version('cadquery-ocp')}"


def test_manifest_modified_eligibility_or_provenance_is_a_miss(cat,tmp_path):
 f=FakeClient(); s=svc(tmp_path,f); r=make_resolved(cat)
 for field in ("production_supported","provenance"):
  a=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); p=a.path.parent/"manifest.json"; a.close()
  data=json.loads(p.read_text(encoding="utf-8"))
  if field=="production_supported": data["input_identity"]["production_supported"]=True
  else: data["input_identity"]["provenance"]["source_id"]="tampered"
  p.write_text(json.dumps(data),encoding="utf-8")
  b=s.get_or_generate(r,{},GenerationPolicy.DEVELOPMENT); assert not b.hit; b.close()
