"""M1.8.1 production catalogue and end-to-end smoke path."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import DriveType, HeadGeometry, HeadedSelection, ThreadCoverage
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.hex_head import build_hex_head_fastener

pytestmark = pytest.mark.cad
ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "datasets"

PAYLOAD = {
    "category": "headed_fastener",
    "head": "hex",
    "drive": "external_hex",
    "diameter_mm": "6",
    "pitch_mm": "1",
    "thread_coverage": "full",
    "standard": {"system": "ISO", "number": "4017", "edition": "2014"},
}


@pytest.fixture
def production_client(tmp_path):
    settings = Settings(
        environment="production",
        catalogue_dir=CATALOGUE,
        development_enabled=False,
        cache_root=tmp_path / "cache",
        artifact_id_secret="m1.8.1-test-secret-0123456789abcdef",
    )
    app = create_app(settings, cache_service=CacheService(settings))
    return app.test_client(), app


def test_catalogue_and_resolution_are_production_only(production_client):
    client, _ = production_client
    catalogue = client.get("/api/v1/catalogue").get_json()
    assert catalogue["mode"] == "production"
    assert catalogue["empty"] is False
    assert len(catalogue["standards"]) == 1
    assert catalogue["standards"][0]["designation"] == "ISO 4017:2014"
    family = catalogue["families"][0]
    assert family["head"] == "hex"
    assert family["lengths_mm"] == ["16.0", "20.0"]
    assert family["representations"] == ["simplified", "visual"]
    resolved = client.post("/api/v1/resolve", json={**PAYLOAD, "length_mm": "16", "representation": "simplified"})
    assert resolved.status_code == 200, resolved.get_json()
    body = resolved.get_json()
    assert body["production_supported"] is True
    assert body["synthetic"] is False
    assert body["standard"]["dataset_id"] == "iso-4017-2014-m6-full-hex"
    assert body["nominal"]["length_mm"] == "16.0"
    assert body["representations"] == ["simplified", "visual"]
    assert body["dimensions"]["head_chamfer_angle_deg"]["source"] == "cad"
    assert body["dimensions"]["head_chamfer_angle_deg"]["value_deg"] == "25.0"
    assert body["dimensions"]["end_chamfer_angle_deg"]["source"] == "cad"
    assert body["dimensions"]["end_chamfer_angle_deg"]["value_deg"] == "40.0"


@pytest.mark.parametrize("length", ["16", "20"])
@pytest.mark.parametrize("representation", ["simplified", "visual"])
def test_production_generate_preview_download(production_client, length, representation):
    client, _ = production_client
    payload = {**PAYLOAD, "length_mm": length, "representation": representation}
    response = client.post("/api/v1/generate", json=payload)
    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    assert body["mode"] == "production" and body["synthetic"] is False
    assert body["actual_representation"] == representation
    artifact = body["artifact"]
    assert body["measurements"]["bbox_mm"][4] == pytest.approx(-float(length), abs=1e-4)
    assert body["measurements"]["bbox_mm"][5] == pytest.approx(4.0, abs=1e-4)
    preview = client.get(artifact["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["X-Preview-Source-Sha256"] == artifact["sha256"]
    assert len(preview.data) > 0
    download = client.get(artifact["download_url"])
    assert download.status_code == 200
    assert len(download.data) == artifact["bytes"]
    assert hashlib.sha256(download.data).hexdigest() == artifact["sha256"]


def test_detailed_is_rejected_on_production(production_client):
    client, _ = production_client
    response = client.post("/api/v1/generate", json={**PAYLOAD, "length_mm": "16", "representation": "detailed"})
    assert response.status_code in {400, 422}


def test_cad_chamfer_angles_reach_the_generator_for_both_lengths():
    catalogue = load_catalogue(CATALOGUE)
    for length in ("16", "20"):
        resolved = resolve(
            catalogue,
            HeadedSelection(
                head=HeadGeometry.HEX,
                drive=DriveType.EXTERNAL_HEX,
                diameter_um=parse_length_um("6"),
                pitch_um=parse_length_um("1"),
                length_um=parse_length_um(length),
                thread_coverage=ThreadCoverage.FULL,
                standard_preference=StandardPreference("ISO", "4017", edition="2014"),
            ),
        )
        assert resolved.dimensions["head_chamfer_angle_deg"].source == "cad"
        assert resolved.dimensions["head_chamfer_angle_deg"].value_mdeg == 25000
        assert resolved.dimensions["end_chamfer_angle_deg"].source == "cad"
        assert resolved.dimensions["end_chamfer_angle_deg"].value_mdeg == 40000
        geometry = build_hex_head_fastener(resolved)
        assert geometry.metadata["head_chamfer_angle_deg"] == 25.0
        assert geometry.metadata["end_chamfer_angle_deg"] == 40.0
        assert geometry.solid.BoundingBox().zmin == pytest.approx(-float(length), abs=1e-6)
