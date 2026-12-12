"""HTTP API v1 tests with a controlled fake cache worker (no CadQuery)."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
import pytest
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService, cache_identity
from fastener_studio.config import Settings
from fastener_studio.domain.classification import selection_to_mapping
from support.domain_fixtures import FIXTURE_DIR

CATALOGUE = FIXTURE_DIR

class FakeWorker:
    def __init__(self): self.calls=0
    def generate_fastener(self,resolved,options,request_id,trusted_development,artifact_destination,max_artifact_bytes=None):
        self.calls+=1; data=b"ISO-10303-21;\nFAKE STEP\n"; Path(artifact_destination).write_bytes(data)
        return {"request_id":request_id,"artifact":{"filename":"generated.step","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()},"actual_representation":options["thread_representation"],"resolved_identity":{"variant":dict(resolved.variant.to_dict())},"geometry_metadata":{},"measurements":{"volume_mm3":1.0,"bbox_mm":[-3,-3,-3,3,3,3]},"validation":{"ok":True}}

def make_app(tmp_path:Path, *, development=True, fake=None, ttl=3600):
 s=Settings(environment="test",catalogue_dir=CATALOGUE,development_enabled=development,cache_root=tmp_path,cache_max_bytes=100_000_000,max_request_bytes=8192,artifact_id_ttl_seconds=ttl,artifact_id_secret="test-secret-0123456789abcdef")
 f=fake or FakeWorker(); cache=CacheService(s,client=f)
 app=create_app(s,cache_service=cache); app.testing=True
 return app,f,cache,s

def hex_payload(diameter="6", length="20", rep="simplified"):
 return {"category":"headed_fastener","head":"hex","drive":"external_hex","diameter_mm":diameter,"pitch_mm":"1","length_mm":length,"thread_coverage":"full","representation":rep,"standard":{"system":"SYNTH","number":"9060"}}

def test_catalogue_and_production_empty(tmp_path):
 app,f,c,s=make_app(tmp_path,development=False); client=app.test_client(); body=client.get("/api/v1/catalogue").get_json(); assert body["mode"]=="production" and body["empty"] is True and body["families"]==[]
 assert client.post("/api/v1/resolve",json=hex_payload()).status_code in (403,404)
 assert client.post("/api/v1/generate",json=hex_payload()).status_code in (403,404)
 assert f.calls==0

def test_development_catalogue_is_dataset_driven_and_excludes_unsupported(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client(); body=client.get("/api/v1/catalogue").get_json(); assert body["mode"]=="development" and body["families"]
 heads=body["enumerations"]["heads"]; assert "low_cylindrical" not in heads and "cylindrical" in heads
 assert "external_hex" in body["enumerations"]["drives"]
 assert not any(item.get("head")=="low_cylindrical" for item in body["families"])

def test_dependent_options(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client()
 body=client.post("/api/v1/catalogue/options",json={"category":"headed_fastener","head":"countersunk"}).get_json()
 assert body["available"] and set(body["options"]["drives"]) >= {"slotted","phillips","pozidriv","internal_hex","hexalobular"}
 body=client.post("/api/v1/catalogue/options",json={"category":"headed_fastener","head":"countersunk","drive":"phillips","diameter_mm":"6"}).get_json()
 assert body["options"]["pitches_mm"]; assert body["options"]["lengths_mm"]
 assert body["standard_ambiguous"] in (True,False)

def test_resolve_fractional_and_validation(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client()
 from fastener_studio.api.catalogue_service import selection_payload
 fractional,_=selection_payload(hex_payload("2.5","12")); assert fractional.diameter_um==2500
 p=hex_payload(); r=client.post("/api/v1/resolve",json=p); assert r.status_code==200 and r.get_json()["selection"]["diameter_um"]==6000
 for bad in ({"category":"headed_fastener"}, {**hex_payload(),"trusted_development":True}, {**hex_payload(),"dimensions":{"x":1}}, {**hex_payload(),"diameter_mm":"6.1234"}):
  r=client.post("/api/v1/resolve",json=bad); assert r.status_code in (400,422), (bad,r.status_code)
 assert client.post("/api/v1/resolve",data="x",content_type="text/plain").status_code==415
 assert client.post("/api/v1/resolve",data="{",content_type="application/json").status_code==400

def test_generation_cache_and_download(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client()
 r=client.post("/api/v1/generate",json=hex_payload()); assert r.status_code==200, r.get_json(); body=r.get_json(); assert body["status"]=="generated" and body["cache"]["hit"] is False and f.calls==1
 aid=body["artifact"]["id"]; assert body["artifact"]["metadata_url"].endswith(aid); assert "path" not in json.dumps(body)
 meta=client.get(f"/api/v1/artifacts/{aid}"); assert meta.status_code==200 and meta.get_json()["artifact"]["sha256"]==body["artifact"]["sha256"]
 assert body["artifact"]["filename"].startswith("HexBolt_")
 assert "_Full_Simplified_SYNTH9060-2026.step" in body["artifact"]["filename"]
 assert "/" not in body["artifact"]["filename"] and ".." not in body["artifact"]["filename"]
 dl=client.get(f"/api/v1/artifacts/{aid}/download"); assert dl.status_code==200; assert dl.headers["Content-Type"].startswith("application/step"); assert dl.headers["Content-Length"]==str(len(dl.data)); assert hashlib.sha256(dl.data).hexdigest()==body["artifact"]["sha256"]; assert "attachment" in dl.headers["Content-Disposition"]; assert body["artifact"]["filename"] in dl.headers["Content-Disposition"]
 r2=client.post("/api/v1/generate",json=hex_payload()); assert r2.get_json()["cache"]["hit"] is True and f.calls==1

def test_artifact_urls_follow_the_request_mount_and_root_remains_available(tmp_path):
 import dataclasses
 app,_,cache,settings=make_app(tmp_path)
 client=create_app(dataclasses.replace(settings,url_prefix="/fastener-studio"),cache_service=cache).test_client()
 for prefix in ("","/fastener-studio"):
  response=client.post(f"{prefix}/api/v1/generate",json=hex_payload())
  assert response.status_code==200, response.get_json()
  artifact=response.get_json()["artifact"]
  base=f"{prefix}/api/v1/artifacts/{artifact['id']}"
  assert artifact["metadata_url"]==base
  assert artifact["preview_url"]==base+"/preview"
  assert artifact["download_url"]==base+"/download"
  assert client.get(artifact["metadata_url"]).status_code==200
  download=client.get(artifact["download_url"])
  assert download.status_code==200
  assert hashlib.sha256(download.data).hexdigest()==artifact["sha256"]

def test_artifact_lease_held_during_stream_and_released(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 from fastener_studio.api.catalogue_service import selection_from_mapping
 from fastener_studio.domain.resolver import resolve
 from fastener_studio.domain.policy import GenerationPolicy
 r=resolve(app.extensions["fastener_studio.catalogue"],selection_from_mapping(body["selection"]))
 key=cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]
 resp=client.get(f"/api/v1/artifacts/{aid}/download",buffered=False); iterator=resp.response; next(iterator); assert cache._active_count(key)>0; resp.close(); assert cache._active_count(key)==0

def test_invalid_artifact_and_eligibility_withdrawal(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 for bad in ("bad","../etc/passwd","a.b.c"):
  assert client.get(f"/api/v1/artifacts/{bad}").status_code==404
 app.extensions["fastener_studio.catalogue"]=__import__("fastener_studio.domain.catalogue",fromlist=["Catalogue"]).Catalogue(())
 assert client.get(f"/api/v1/artifacts/{aid}").status_code==404

@pytest.mark.parametrize("payload",[
 {"category":"headed_fastener","head":"low_cylindrical","drive":"internal_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full"},
 {"category":"washer","washer_geometry":"split_spring","diameter_mm":"6"},
 {"category":"headed_fastener","head":"hex","drive":"internal_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full"},
])
def test_unsupported_configurations_are_rejected(tmp_path,payload):
 app,_,_,_=make_app(tmp_path); r=app.test_client().post("/api/v1/resolve",json=payload); assert r.status_code==422, (payload,r.status_code)


@pytest.mark.parametrize("payload",[
 {"category":"headed_fastener","head":"hex","drive":"external_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full","standard":{"system":"SYNTH","number":"9060"}},
 {"category":"headed_fastener","head":"cylindrical","drive":"internal_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full","standard":{"system":"SYNTH","number":"9070"}},
 {"category":"headed_fastener","head":"countersunk","drive":"phillips","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full","standard":{"system":"SYNTH","number":"9077"}},
 {"category":"washer","washer_geometry":"flat","diameter_mm":"6","standard":{"system":"SYNTH","number":"9075"}},
 {"category":"nut","nut_geometry":"hex","diameter_mm":"6","pitch_mm":"1","standard":{"system":"SYNTH","number":"9076"}},
 {"category":"set_screw","point":"cup","drive":"internal_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"12","standard":{"system":"SYNTH","number":"9080"}},
])
def test_all_six_families_generate_through_api(tmp_path,payload):
 app,f,_,_=make_app(tmp_path); r=app.test_client().post("/api/v1/generate",json=payload); assert r.status_code==200, r.get_json(); assert r.get_json()["artifact"]["bytes"]>0; assert f.calls==1

def test_artifact_expiry_and_environment_isolation(tmp_path):
 from fastener_studio.api import artifacts as artifact_module
 app,_,_,_=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 original=artifact_module.time.time
 try:
  artifact_module.time.time=lambda: original()+7200
  assert client.get(f"/api/v1/artifacts/{aid}").status_code==404
 finally: artifact_module.time.time=original
 app2,_,_,_=make_app(tmp_path/"prod",development=False)
 assert app2.test_client().get(f"/api/v1/artifacts/{aid}").status_code==404

def test_oversized_api_body_is_rejected(tmp_path):
 app,_,_,s=make_app(tmp_path); client=app.test_client(); huge={"category":"headed_fastener","head":"hex","drive":"external_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full","padding":"x"*20000}
 r=client.post("/api/v1/resolve",json=huge); assert r.status_code==413


class FailingCache:
 def __init__(self,error): self.error=error
 def get_or_generate(self,*a,**k): raise self.error

def test_worker_failures_map_to_structured_http(tmp_path):
 from fastener_studio.cad.client import WorkerTimeout
 from fastener_studio.cad.concurrency import WorkerSaturated
 for error,expected in ((WorkerTimeout(1),503),(WorkerSaturated(1),503)):
  s=Settings(environment="test",catalogue_dir=CATALOGUE,development_enabled=True,cache_root=tmp_path,cache_max_bytes=100_000_000,artifact_id_secret="test-secret-0123456789abcdef")
  app=create_app(s,cache_service=FailingCache(error)); r=app.test_client().post("/api/v1/generate",json=hex_payload()); assert r.status_code==expected and r.get_json()["error"]["code"]==error.code

def test_detailed_representation_is_rejected(tmp_path):
 app,_,_,_=make_app(tmp_path); r=app.test_client().post("/api/v1/resolve",json={**hex_payload(),"representation":"detailed"}); assert r.status_code==422 and r.get_json()["error"]["code"]=="unsupported_representation"

def test_catalogue_and_options_do_not_use_worker(tmp_path):
 app,f,_,_=make_app(tmp_path); client=app.test_client(); assert client.get("/api/v1/catalogue").status_code==200; assert client.post("/api/v1/catalogue/options",json={"category":"headed_fastener"}).status_code==200; assert f.calls==0

def test_unsupported_options_field_is_rejected(tmp_path):
 app,_,_,_=make_app(tmp_path); r=app.test_client().post("/api/v1/catalogue/options",json={"category":"headed_fastener","trusted_development":True}); assert r.status_code==400


def _artifact_key(cache,app,body):
 from fastener_studio.api.catalogue_service import selection_from_mapping
 from fastener_studio.domain.resolver import resolve
 from fastener_studio.domain.policy import GenerationPolicy
 from fastener_studio.cad.cache import cache_identity
 r=resolve(app.extensions["fastener_studio.catalogue"],selection_from_mapping(body["selection"]))
 return cache_identity(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)[0]

def test_artifact_identity_is_bound_to_cache_key_and_checksum(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 signer=app.extensions["fastener_studio.artifact_signer"]; sel=body["selection"]
 wrong=signer.issue(sel,"simplified","development","0"*64,body["artifact"]["sha256"],body["artifact"]["bytes"])
 assert client.get(f"/api/v1/artifacts/{wrong}").status_code==404
 wrong_sha=signer.issue(sel,"simplified","development",_artifact_key(cache,app,body),"0"*64,body["artifact"]["bytes"])
 assert client.get(f"/api/v1/artifacts/{wrong_sha}").status_code==404
 bad=aid[:-2]+("aa" if not aid.endswith("aa") else "bb")
 assert client.get(f"/api/v1/artifacts/{bad}").status_code==404

def test_artifact_identity_rejects_changed_dataset_or_compatibility(tmp_path,monkeypatch):
 import dataclasses
 from fastener_studio.domain.catalogue import Catalogue
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 cat=app.extensions["fastener_studio.catalogue"]; target=next(d for d in cat if d.dataset_id=="synth-hex-9060"); changed=dataclasses.replace(target,standard=dataclasses.replace(target.standard,dataset_revision="changed-revision")); app.extensions["fastener_studio.catalogue"]=Catalogue(tuple(changed if d is target else d for d in cat))
 assert client.get(f"/api/v1/artifacts/{aid}").status_code==404
 # A changed canonical identity (simulated compatibility revision) invalidates the old token.
 app.extensions["fastener_studio.catalogue"]=cat
 import fastener_studio.api.v1 as v1
 monkeypatch.setattr(v1,"cache_identity",lambda *a,**k:("f"*64,"development"))
 assert client.get(f"/api/v1/artifacts/{aid}").status_code==404

def test_artifact_replacement_is_rejected(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 artifact=next((tmp_path/"development").rglob("artifact.step")); artifact.write_bytes(b"replacement")
 assert client.get(f"/api/v1/artifacts/{aid}").status_code==404

def test_download_close_before_iteration_and_head_release_lease(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]; key=_artifact_key(cache,app,body)
 resp=client.get(f"/api/v1/artifacts/{aid}/download",buffered=False); assert cache._active_count(key)>0; resp.close(); assert cache._active_count(key)==0
 head=client.head(f"/api/v1/artifacts/{aid}/download"); assert head.status_code==200; assert head.data==b""; assert cache._active_count(key)==0

def test_streaming_exception_and_response_construction_failure_release(tmp_path,monkeypatch):
 import fastener_studio.api.v1 as v1
 from types import SimpleNamespace
 class R:
  def __init__(self): self.closed=0
  def close(self): self.closed+=1
 r=R(); stream=v1._ArtifactStream(r,tmp_path/"missing.step")
 with pytest.raises(FileNotFoundError): next(stream)
 assert r.closed==1; stream.close(); assert r.closed==1
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]; key=_artifact_key(cache,app,body)
 monkeypatch.setattr(v1,"Response",lambda *a,**k: (_ for _ in ()).throw(RuntimeError("construct")))
 response=client.get(f"/api/v1/artifacts/{aid}/download")
 assert response.status_code==500
 assert cache._active_count(key)==0

def test_error_correlation_headers_and_bounded_deep_json(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client(); r=client.post("/api/v1/resolve",json={"category":"headed_fastener"}); assert r.status_code in (400,422); assert len(r.headers["X-Request-Id"])==12
 deep={"category":"headed_fastener"}; cur=deep
 for _ in range(20): cur["x"]={"y":{}}; cur=cur["x"]
 r=client.post("/api/v1/resolve",json=deep); assert r.status_code==400
 assert "traceback" not in json.dumps(r.get_json()).lower()


def test_dependent_filters_reject_incompatible_stale_selection(tmp_path):
 app,_,_,_=make_app(tmp_path); client=app.test_client()
 r=client.post("/api/v1/catalogue/options",json={"category":"headed_fastener","head":"hex","drive":"internal_hex"}).get_json()
 assert r["available"] is False and r["options"]["drives"]==[]
 r=client.post("/api/v1/catalogue/options",json={"category":"headed_fastener","head":"countersunk","drive":"phillips","diameter_mm":"6","pitch_mm":"9"}).get_json()
 assert r["options"]["pitches_mm"]==[] and r["options"]["lengths_mm"]==[]
 r=client.post("/api/v1/catalogue/options",json={"category":"set_screw","point":"cup"}).get_json()
 assert set(r["options"]["drives"]) <= {"internal_hex","slotted"} and r["options"]["points"]==["cup"]
 r=client.post("/api/v1/catalogue/options",json={"category":"washer","washer_geometry":"flat"}).get_json()
 assert r["options"]["representations"]==["not_applicable"]

def test_development_requires_loopback_and_is_default_off():
 from fastener_studio.config import ConfigurationError, Settings
 with pytest.raises(ConfigurationError): Settings(environment="test",development_enabled=True,host="0.0.0.0")
 assert Settings(environment="test").development_enabled is False

def test_complete_stream_and_repeated_close_release(tmp_path):
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]; key=_artifact_key(cache,app,body)
 resp=client.get(f"/api/v1/artifacts/{aid}/download"); assert resp.status_code==200; assert resp.data; assert cache._active_count(key)==0
 resp.close(); resp.close(); assert cache._active_count(key)==0


def test_resolved_dimension_change_invalidates_signed_artifact(tmp_path):
 import dataclasses
 from fastener_studio.domain.catalogue import Catalogue
 app,f,cache,s=make_app(tmp_path); client=app.test_client(); body=client.post("/api/v1/generate",json=hex_payload()).get_json(); aid=body["artifact"]["id"]
 cat=app.extensions["fastener_studio.catalogue"]; target=next(d for d in cat if d.dataset_id=="synth-hex-9060")
 def changed_size(size):
  dims=dict(size.dimensions)
  if "head_height" in dims:
   dims["audit_marker"] = dataclasses.replace(
    dims["head_height"], key="audit_marker", nominal=1234, cad=None, minimum=None, maximum=None
   )
  return dataclasses.replace(size,dimensions=dims)
 changed=dataclasses.replace(target,sizes=tuple(changed_size(size) for size in target.sizes))
 app.extensions["fastener_studio.catalogue"]=Catalogue(tuple(changed if d is target else d for d in cat))
 assert client.get(f"/api/v1/artifacts/{aid}").status_code==404
