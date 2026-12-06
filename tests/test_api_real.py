"""Real-worker API end-to-end verification."""
from __future__ import annotations
import hashlib
from pathlib import Path
import pytest
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import Settings
from fastener_studio.export.step import import_step
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad

def app_for(tmp_path:Path,development=True):
 s=Settings(environment="test",catalogue_dir=FIXTURE_DIR,development_enabled=development,cache_root=tmp_path,cache_max_bytes=100_000_000,artifact_id_secret="test-secret-0123456789abcdef")
 cache=CacheService(s); app=create_app(s,cache_service=cache); return app,cache
HEX={"category":"headed_fastener","head":"hex","drive":"external_hex","diameter_mm":"6","pitch_mm":"1","length_mm":"20","thread_coverage":"full","representation":"simplified","standard":{"system":"SYNTH","number":"9001"}}
VISUAL={**HEX,"representation":"visual"}
WASHER={"category":"washer","washer_geometry":"flat","diameter_mm":"6","standard":{"system":"SYNTH","number":"9075"}}

def test_real_api_generate_download_hit_and_families(tmp_path):
 app,cache=app_for(tmp_path); client=app.test_client(); r=client.post("/api/v1/generate",json=HEX); assert r.status_code==200,r.get_json(); body=r.get_json(); assert body["cache"]["hit"] is False; before=cache._client.last_process
 dl=client.get(body["artifact"]["download_url"]); assert dl.status_code==200; assert dl.headers["Content-Length"]==str(len(dl.data)); assert hashlib.sha256(dl.data).hexdigest()==body["artifact"]["sha256"]
 step=tmp_path/"dl.step"; step.write_bytes(dl.data); solid=import_step(step); assert len(solid.Solids())==1 and solid.isValid()
 r2=client.post("/api/v1/generate",json=HEX); assert r2.status_code==200 and r2.get_json()["cache"]["hit"] is True; assert cache._client.last_process is before
 rv=client.post("/api/v1/generate",json=VISUAL); assert rv.status_code==200 and rv.get_json()["actual_representation"]=="visual"
 rw=client.post("/api/v1/generate",json=WASHER); assert rw.status_code==200 and rw.get_json()["actual_representation"]=="not_applicable" and rw.get_json()["artifact"]["bytes"]>0

def test_real_api_production_rejects_synthetic_before_worker(tmp_path):
 app,cache=app_for(tmp_path,development=False); client=app.test_client(); assert client.get("/api/v1/catalogue").get_json()["empty"] is True; assert client.post("/api/v1/generate",json=HEX).status_code in (403,404); assert cache._client.last_process is None
