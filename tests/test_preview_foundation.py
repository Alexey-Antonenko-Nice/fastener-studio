"""Focused tests for the M1.6.4.1 preview foundation (no CadQuery)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.cad.preview import PreviewData, PreviewService, PreviewUnavailable, preview_identity
from fastener_studio.config import Settings
from fastener_studio.cad import protocol
from fastener_studio.domain.classification import HeadedSelection, HeadGeometry, DriveType, ThreadCoverage, selection_to_mapping
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um as MM
from support.domain_fixtures import FIXTURE_DIR, fixture_catalogue


class FakeWorker:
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


class FakePreviewService:
    def __init__(self, data=b"FSPV\x01\x00\x00\x00\x00\x00\x00\x00", *, error=None):
        self.data = data
        self.error = error
        self.calls = []

    def generate(self, path, *, source_sha256, source_bytes, namespace=None, source_step_cache_key=None):
        self.calls.append({"path": str(path), "source_sha256": source_sha256, "source_bytes": source_bytes})
        if self.error is not None:
            raise self.error
        identity = preview_identity(source_sha256)
        return PreviewData(
            data=self.data,
            identity=identity,
            source_sha256=source_sha256,
            metadata={"format": "indexed-mesh-v1", "format_version": 1, "vertex_count": 3,
                      "triangle_count": 1, "linear_deflection_mm": 0.02,
                      "angular_deflection_rad": 0.2, "crease_angle_deg": 35,
                      "validation": {"ok": True}},
        )


def make_app(tmp_path: Path):
    settings = Settings(
        environment="test", catalogue_dir=FIXTURE_DIR, development_enabled=True,
        cache_root=tmp_path, cache_max_bytes=100_000_000,
        artifact_id_secret="preview-test-0123456789abcdef",
    )
    worker = FakeWorker()
    app = create_app(settings, cache_service=CacheService(settings, worker))
    preview = FakePreviewService()
    app.extensions["fastener_studio.preview"] = preview
    return app, preview


def payload_9060():
    return {
        "category": "headed_fastener", "head": "hex", "drive": "external_hex",
        "diameter_mm": "6", "pitch_mm": "1", "length_mm": "20",
        "thread_coverage": "full", "representation": "simplified",
        "standard": {"system": "SYNTH", "number": "9060"},
    }


def test_preview_identity_is_deterministic_and_source_bound():
    first = preview_identity("a" * 64)
    assert first == preview_identity("a" * 64)
    assert first != preview_identity("b" * 64)
    changed = dict(preview_identity.__defaults__ or {})
    assert first != preview_identity("a" * 64, settings={
        "format": "indexed-mesh-v1", "format_version": 1,
        "linear_deflection_mm": 0.01, "angular_deflection_rad": 0.2,
        "crease_angle_deg": 35, "exporter_revision": "different",
    })


def test_preview_endpoint_uses_artifact_identity_and_safe_headers(tmp_path: Path):
    app, preview = make_app(tmp_path)
    client = app.test_client()
    body = client.post("/api/v1/generate", json=payload_9060()).get_json()
    assert "preview_url" in body["artifact"]
    response = client.get(body["artifact"]["preview_url"])
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("application/vnd.fastener.preview-mesh")
    assert response.headers["Content-Length"] == str(len(preview.data))
    assert response.headers["X-Preview-Format"] == "indexed-mesh-v1"
    assert response.headers["X-Preview-Source-Sha256"] == body["artifact"]["sha256"]
    assert response.headers["X-Preview-Identity"] == preview_identity(body["artifact"]["sha256"])
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Preview-Cache"] == "MISS"
    assert len(preview.calls) == 1
    assert preview.calls[0]["source_sha256"] == body["artifact"]["sha256"]


def test_preview_endpoint_rejects_invalid_and_test_only_tokens(tmp_path: Path):
    app, preview = make_app(tmp_path)
    client = app.test_client()
    assert client.get("/api/v1/artifacts/not-a-token/preview").status_code == 404
    assert preview.calls == []

    full = fixture_catalogue()
    resolved = resolve(full, HeadedSelection(
        head=HeadGeometry.CYLINDRICAL, drive=DriveType.INTERNAL_HEX,
        diameter_um=MM("6"), pitch_um=MM("1"), length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9010"),
    ))
    signer = app.extensions["fastener_studio.artifact_signer"]
    token = signer.issue(resolved.selection, "simplified", "development", "a" * 64, "b" * 64, 1)
    assert client.get(f"/api/v1/artifacts/{token}/preview").status_code == 404
    assert preview.calls == []


def test_preview_failure_is_structured_and_does_not_touch_artifact(tmp_path: Path):
    app, preview = make_app(tmp_path)
    preview.error = PreviewUnavailable("Preview could not be generated.")
    client = app.test_client()
    body = client.post("/api/v1/generate", json=payload_9060()).get_json()
    response = client.get(body["artifact"]["preview_url"])
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "preview_unavailable"
    assert client.get(body["artifact"]["metadata_url"]).status_code == 200
    assert client.get(body["artifact"]["download_url"]).status_code == 200


class _LimitClient:
    def tessellate_artifact(self, source, *, source_sha256, source_bytes, timeout=None,
                            preview_destination=None, max_preview_bytes=None):
        data = b"FSPV\x01\x00\x00\x00\x00\x00\x00\x00"
        preview_destination.write_bytes(data)
        return {"preview": {
            "filename": "preview.bin", "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "source_sha256": source_sha256,
            "format": "indexed-mesh-v1", "format_version": 1,
            "vertex_count": protocol.MAX_PREVIEW_VERTICES + 1,
            "triangle_count": protocol.MAX_PREVIEW_TRIANGLES + 1,
            "linear_deflection_mm": 0.02, "angular_deflection_rad": 0.2, "crease_angle_deg": 35,
            "validation": {"ok": True},
        }}


def test_preview_service_enforces_resource_limits(tmp_path: Path):
    settings = Settings(environment="test", catalogue_dir=FIXTURE_DIR, development_enabled=True,
                        cache_root=tmp_path, artifact_id_secret="preview-test-0123456789abcdef")
    source = tmp_path / "source.step"
    source.write_bytes(b"not really step")
    with pytest.raises(PreviewUnavailable) as caught:
        PreviewService(settings, _LimitClient()).generate(source, source_sha256="a" * 64, source_bytes=15)
    assert caught.value.code == "preview_unavailable"
    assert "resource limit" in caught.value.message
