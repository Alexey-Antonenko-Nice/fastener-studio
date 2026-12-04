"""Real-worker cache integration tests."""
from __future__ import annotations
from pathlib import Path
import pytest
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection,HeadGeometry,DriveType,ThreadCoverage,WasherSelection
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import import_step
from support.domain_fixtures import FIXTURE_DIR
pytestmark=pytest.mark.cad
M=parse_length_um
@pytest.fixture(scope="module")
def cat(): return load_catalogue(FIXTURE_DIR)
def hex_resolved(cat): return resolve(cat,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=M("6"),pitch_um=M("1"),length_um=M("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
def washer(cat): return resolve(cat,WasherSelection(geometry="flat",diameter_um=M("6"),form="A",standard_preference=StandardPreference("SYNTH","9075")))
def test_real_worker_cache_hit_miss_and_step(cat,tmp_path:Path):
 settings=Settings(environment="test",cache_root=tmp_path,cache_max_bytes=100_000_000)
 svc=CacheService(settings); r=hex_resolved(cat)
 first=svc.get_or_generate(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)
 assert not first.hit; assert first.path.is_file(); solid=import_step(first.path); assert len(solid.Solids())==1 and solid.isValid()
 before=svc._client.last_process; first.close()
 second=svc.get_or_generate(r,{"thread_representation":"simplified"},GenerationPolicy.DEVELOPMENT)
 assert second.hit; assert svc._client.last_process is before; assert second.artifact.sha256==first.artifact.sha256; second.close()
 visual=svc.get_or_generate(r,{"thread_representation":"visual"},GenerationPolicy.DEVELOPMENT); assert not visual.hit; visual.close()
 w=svc.get_or_generate(washer(cat),{},GenerationPolicy.DEVELOPMENT); assert not w.hit and w.path.is_file(); w.close()
