"""Persistent preview sidecar cache tests (no CadQuery)."""

from __future__ import annotations

import hashlib
import json
import struct
import threading
import time
from pathlib import Path

import pytest

from fastener_studio.cad.client import WorkerTimeout
from fastener_studio.cad.preview import PreviewUnavailable, preview_identity
from fastener_studio.cad.preview_cache import (
    PREVIEW_CACHE_DIRNAME,
    PreviewCacheBusy,
    PreviewCacheCapacity,
    PreviewCacheService,
)
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import ConfigurationError, Settings
from support.domain_fixtures import FIXTURE_DIR


def mesh_bytes(vertices=3, triangles=1, *, version=1, magic=b"FSPV") -> bytes:
    positions = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    normals = [(0.0, 0.0, 1.0)] * len(positions)
    indices = [0, 1, 2]
    header = struct.pack("<4sHHII", magic, version, 0, len(positions), len(indices) // 3)
    return (
        header
        + b"".join(struct.pack("<3f", *p) for p in positions)
        + b"".join(struct.pack("<3f", *n) for n in normals)
        + b"".join(struct.pack("<I", i) for i in indices)
    )


class FakePreviewWorker:
    def __init__(self, *, delay: float = 0.0, failure: BaseException | None = None):
        self.calls = 0
        self.delay = delay
        self.failure = failure
        self._lock = threading.Lock()

    def tessellate_artifact(self, source, *, source_sha256, source_bytes, timeout=None,
                            preview_destination=None, max_preview_bytes=None):
        with self._lock:
            self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        if self.failure is not None:
            raise self.failure
        data = mesh_bytes()
        Path(preview_destination).write_bytes(data)
        return {"preview": {
            "filename": "preview.bin", "source_sha256": source_sha256,
            "format": "indexed-mesh-v1", "format_version": 1,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "vertex_count": 3, "triangle_count": 1,
            "source_vertex_count": 3, "source_triangle_count": 1,
            "bbox_mm": [0.0, 1.0, 0.0, 1.0, 0.0, 0.0],
            "shape_bbox_mm": [0.0, 1.0, 0.0, 1.0, 0.0, 0.0],
            "shape_volume_mm3": 1.0, "mesh_volume_mm3": 1.0,
            "linear_deflection_mm": 0.02, "angular_deflection_rad": 0.2, "crease_angle_deg": 35,
            "validation": {"ok": True, "volume_relative_deviation": 0.0, "bbox_error_mm": 0.0},
            "timing": {},
        }}


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        environment="test", cache_root=tmp_path,
        artifact_id_secret="preview-cache-test-0123456789abcdef",
    )
    values.update(overrides)
    return Settings(**values)


def source_file(tmp_path: Path, name="source.step", data=b"ISO-10303-21;\nSTEP\n") -> tuple[Path, str, int]:
    path = tmp_path / name
    path.write_bytes(data)
    return path, hashlib.sha256(data).hexdigest(), len(data)


def test_cold_warm_and_service_recreation(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)
    cold = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert cold.cache_hit is False and worker.calls == 1
    cold.close()
    warm = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert warm.cache_hit is True and worker.calls == 1 and warm.data == cold.data
    warm.close()

    restarted = PreviewCacheService(make_settings(tmp_path), worker)
    after = restarted.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert after.cache_hit is True and worker.calls == 1
    after.close()


def test_identity_distinguishes_source_and_settings():
    first = preview_identity("a" * 64)
    assert first == preview_identity("a" * 64)
    assert first != preview_identity("b" * 64)
    changed = preview_identity("a" * 64, settings={"linear_deflection_mm": 0.01})
    assert first != changed
    assert changed != preview_identity("a" * 64, settings={"linear_deflection_mm": 0.02})


def test_namespace_entries_are_separate(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)
    for namespace in ("development", "production"):
        item = service.generate(source, source_sha256=sha, source_bytes=size, namespace=namespace)
        item.close()
    assert worker.calls == 2
    report = service.storage_report()
    assert report["completed_entries"] == 2
    assert (tmp_path / PREVIEW_CACHE_DIRNAME / "development").is_dir()
    assert (tmp_path / PREVIEW_CACHE_DIRNAME / "production").is_dir()


def test_corrupt_preview_and_manifest_are_regenerated(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)
    item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    identity = item.identity
    item.close()
    entry = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / identity[:2] / identity
    (entry / "preview.bin").write_bytes(b"broken")
    repaired = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert worker.calls == 2 and repaired.cache_hit is False
    repaired.close()

    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    manifest["preview"]["sha256"] = "0" * 64
    (entry / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    repaired = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert worker.calls == 3 and repaired.cache_hit is False
    repaired.close()


def test_invalid_binary_header_is_regenerated(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)
    item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    identity = item.identity
    item.close()
    entry = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / identity[:2] / identity
    bad = mesh_bytes(version=99)
    (entry / "preview.bin").write_bytes(bad)
    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    manifest["preview"]["bytes"] = len(bad)
    manifest["preview"]["sha256"] = hashlib.sha256(bad).hexdigest()
    (entry / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    repaired = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert worker.calls == 2 and repaired.cache_hit is False
    repaired.close()


def test_source_identity_mismatch_is_rejected_and_regenerated(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)
    item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    item.close()
    wrong = "f" * 64
    repaired = service.generate(source, source_sha256=wrong, source_bytes=size, namespace="development")
    assert worker.calls == 2
    assert repaired.identity == preview_identity(wrong)
    repaired.close()


def test_entry_quota_evicts_oldest_inactive_entry(tmp_path: Path):
    source_a, sha_a, size_a = source_file(tmp_path, "a.step", b"STEP A")
    source_b, sha_b, size_b = source_file(tmp_path, "b.step", b"STEP B")
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path, preview_cache_max_entries=1), worker)
    first = service.generate(source_a, source_sha256=sha_a, source_bytes=size_a, namespace="development")
    first.close()
    second = service.generate(source_b, source_sha256=sha_b, source_bytes=size_b, namespace="development")
    second.close()
    assert worker.calls == 2
    assert service.storage_report()["completed_entries"] == 1
    final = service.generate(source_a, source_sha256=sha_a, source_bytes=size_a, namespace="development")
    assert final.cache_hit is False
    final.close()


def test_active_lease_blocks_eviction(tmp_path: Path):
    source_a, sha_a, size_a = source_file(tmp_path, "a.step", b"STEP A")
    source_b, sha_b, size_b = source_file(tmp_path, "b.step", b"STEP B")
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path, preview_cache_max_entries=1), worker)
    held = service.generate(source_a, source_sha256=sha_a, source_bytes=size_a, namespace="development")
    with pytest.raises(PreviewCacheCapacity):
        service.generate(source_b, source_sha256=sha_b, source_bytes=size_b, namespace="development")
    held.close()
    released = service.generate(source_b, source_sha256=sha_b, source_bytes=size_b, namespace="development")
    released.close()
    assert service.storage_report()["completed_entries"] == 1


def test_concurrent_same_key_has_one_tessellation(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker(delay=0.15)
    service = PreviewCacheService(make_settings(tmp_path), worker)
    results = []
    errors = []

    def run():
        try:
            item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
            results.append(item.cache_hit)
            item.close()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert errors == []
    assert worker.calls == 1
    assert sorted(results) == [False, True]


def test_bounded_wait_returns_preview_cache_busy(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker(delay=0.4)
    service = PreviewCacheService(make_settings(tmp_path, cache_wait_seconds=0.05), worker)
    started = threading.Event()
    release = threading.Event()

    def first():
        started.set()
        item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
        release.wait(2)
        item.close()

    thread = threading.Thread(target=first)
    thread.start()
    assert started.wait(2)
    deadline = time.time() + 2
    while worker.calls == 0 and time.time() < deadline:
        time.sleep(0.01)
    assert worker.calls == 1
    with pytest.raises(PreviewCacheBusy):
        service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    release.set()
    thread.join(timeout=5)
    assert worker.calls == 1


def test_worker_failure_leaves_no_entry_and_retry_works(tmp_path: Path):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker(failure=WorkerTimeout(1.0))
    service = PreviewCacheService(make_settings(tmp_path), worker)
    with pytest.raises(WorkerTimeout):
        service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    assert service.storage_report()["completed_entries"] == 0
    worker.failure = None
    item = service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    item.close()
    assert worker.calls == 2


def test_atomic_publication_failure_cleans_staging(tmp_path: Path, monkeypatch):
    source, sha, size = source_file(tmp_path)
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path), worker)

    def fail(*_args, **_kwargs):
        raise OSError("publish failed")

    monkeypatch.setattr(service, "_publish", fail)
    with pytest.raises(OSError):
        service.generate(source, source_sha256=sha, source_bytes=size, namespace="development")
    report = service.storage_report()
    assert report["completed_entries"] == 0
    assert report["staging_entries"] == 0


def test_step_cache_maintenance_ignores_preview_tree(tmp_path: Path):
    settings = make_settings(tmp_path)
    previews = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / "aa"
    previews.mkdir(parents=True)
    (previews / "aa" / "preview.bin").parent.mkdir(exist_ok=True)
    cache = CacheService(settings, FakePreviewWorker())
    assert cache.storage_report()["completed_entries"] == 0
    cache._maintenance()
    assert previews.exists()


class FakeStepWorker:
    def __init__(self):
        self.calls = 0

    def generate_fastener(self, resolved, options, request_id, trusted_development,
                          artifact_destination, max_artifact_bytes=None):
        self.calls += 1
        data = b"ISO-10303-21;\nFAKE STEP\n"
        Path(artifact_destination).write_bytes(data)
        return {
            "request_id": request_id,
            "artifact": {"filename": "generated.step", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()},
            "actual_representation": options["thread_representation"],
            "resolved_identity": {"variant": dict(resolved.variant.to_dict())},
            "geometry_metadata": {},
            "measurements": {"volume_mm3": 1.0, "bbox_mm": [-3, -3, -3, 3, 3, 3]},
            "validation": {"ok": True},
        }


def _generation_payload():
    return {"category": "headed_fastener", "head": "hex", "drive": "external_hex",
            "diameter_mm": "6", "pitch_mm": "1", "length_mm": "20", "thread_coverage": "full",
            "representation": "simplified", "standard": {"system": "SYNTH", "number": "9060"}}


def test_api_preview_cache_hit_and_restart(tmp_path: Path):
    settings = make_settings(tmp_path, catalogue_dir=FIXTURE_DIR, development_enabled=True)
    step_worker = FakeStepWorker()
    preview_worker = FakePreviewWorker()
    app = create_app(settings, cache_service=CacheService(settings, step_worker))
    app.extensions["fastener_studio.preview"] = PreviewCacheService(settings, preview_worker)
    client = app.test_client()
    body = client.post("/api/v1/generate", json=_generation_payload()).get_json()
    first = client.get(body["artifact"]["preview_url"])
    assert first.status_code == 200 and first.headers["X-Preview-Cache"] == "MISS"
    second = client.get(body["artifact"]["preview_url"])
    assert second.status_code == 200 and second.headers["X-Preview-Cache"] == "HIT"
    assert second.data == first.data
    assert preview_worker.calls == 1
    identity = second.headers["X-Preview-Identity"]
    entry = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / identity[:2] / identity
    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_sha256"] == body["artifact"]["sha256"]
    assert manifest["source_step_cache_key"]
    assert "token" not in json.dumps(manifest).lower()

    # A fresh application instance over the same root serves the cached preview.
    restarted = create_app(settings, cache_service=CacheService(settings, step_worker))
    restarted.extensions["fastener_studio.preview"] = PreviewCacheService(settings, preview_worker)
    restarted_client = restarted.test_client()
    new_body = restarted_client.post("/api/v1/generate", json=_generation_payload()).get_json()
    after_restart = restarted_client.get(new_body["artifact"]["preview_url"])
    assert after_restart.status_code == 200
    assert after_restart.headers["X-Preview-Cache"] == "HIT"
    assert preview_worker.calls == 1


def test_preview_cache_settings_defaults_and_validation(tmp_path: Path):
    settings = make_settings(tmp_path)
    assert settings.preview_cache_max_bytes == 256 * 1024 * 1024
    assert settings.preview_cache_max_entries == 1000
    assert settings.preview_cache_retention_days == 30
    assert settings.preview_cache_staging_max_age_seconds == 3600
    with pytest.raises(ConfigurationError):
        Settings(environment="test", cache_root=tmp_path, preview_cache_max_entries=0)
    with pytest.raises(ConfigurationError):
        Settings(environment="test", cache_root=tmp_path, preview_cache_max_bytes=0)


def test_retention_and_staging_cleanup(tmp_path: Path):
    source_a, sha_a, size_a = source_file(tmp_path, "old.step", b"OLD")
    source_b, sha_b, size_b = source_file(tmp_path, "new.step", b"NEW")
    worker = FakePreviewWorker()
    service = PreviewCacheService(make_settings(tmp_path, preview_cache_retention_days=1), worker)
    old = service.generate(source_a, source_sha256=sha_a, source_bytes=size_a, namespace="development")
    identity = old.identity
    old.close()
    entry = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / identity[:2] / identity
    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    manifest["created_at"] = "2000-01-01T00:00:00+00:00"
    (entry / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    stage = tmp_path / PREVIEW_CACHE_DIRNAME / "development" / ".staging-old"
    stage.mkdir(parents=True)
    old_time = time.time() - 7200
    import os
    os.utime(stage, (old_time, old_time))
    quarantine = tmp_path / PREVIEW_CACHE_DIRNAME / ".corrupt" / "old-entry"
    quarantine.mkdir(parents=True)
    os.utime(quarantine, (time.time() - 8 * 24 * 3600, time.time() - 8 * 24 * 3600))
    new = service.generate(source_b, source_sha256=sha_b, source_bytes=size_b, namespace="development")
    new.close()
    report = service.storage_report()
    assert report["completed_entries"] == 1
    assert report["staging_entries"] == 0
    assert report["quarantine_entries"] == 0
    assert not entry.exists()
    assert not quarantine.exists()


def test_preview_is_not_served_when_source_step_is_missing(tmp_path: Path):
    settings = make_settings(tmp_path, catalogue_dir=FIXTURE_DIR, development_enabled=True)
    step_worker = FakeStepWorker()
    preview_worker = FakePreviewWorker()
    app = create_app(settings, cache_service=CacheService(settings, step_worker))
    app.extensions["fastener_studio.preview"] = PreviewCacheService(settings, preview_worker)
    client = app.test_client()
    body = client.post("/api/v1/generate", json=_generation_payload()).get_json()
    assert client.get(body["artifact"]["preview_url"]).status_code == 200
    artifacts = list((tmp_path / "development").glob("*/*/artifact.step"))
    assert len(artifacts) == 1
    artifacts[0].unlink()
    assert client.get(body["artifact"]["preview_url"]).status_code == 404


def test_expired_token_cannot_read_preview(tmp_path: Path):
    settings = make_settings(tmp_path, catalogue_dir=FIXTURE_DIR, development_enabled=True,
                             artifact_id_ttl_seconds=1)
    step_worker = FakeStepWorker()
    preview_worker = FakePreviewWorker()
    app = create_app(settings, cache_service=CacheService(settings, step_worker))
    app.extensions["fastener_studio.preview"] = PreviewCacheService(settings, preview_worker)
    client = app.test_client()
    body = client.post("/api/v1/generate", json=_generation_payload()).get_json()
    time.sleep(2.1)
    response = client.get(body["artifact"]["preview_url"])
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "artifact_expired"
    assert preview_worker.calls == 0
