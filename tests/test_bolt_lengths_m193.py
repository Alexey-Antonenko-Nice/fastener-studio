"""M1.9.3 expanded ISO 4017 bolt length coverage."""
from __future__ import annotations

import hashlib
from contextlib import closing
from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import Settings
from fastener_studio.export.step import import_step

pytestmark = pytest.mark.cad
ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "datasets"

BOLT_LENGTHS = {
    "6": [8, 10, 12, 14, 16, 18, 20, 22, 25, 30, 35, 40, 45, 50, 55, 60, 65],
    "8": [10, 12, 14, 16, 18, 20, 22, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80],
    "10": [16, 18, 20, 22, 25, 28, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 90],
}
PITCH = {"6": "1", "8": "1.25", "10": "1.5"}
HEAD_HEIGHT = {"6": 4.0, "8": 5.3, "10": 6.4}
WAF = {"6": 10.0, "8": 13.0, "10": 16.0}


@pytest.fixture
def production_client(tmp_path):
    settings = Settings(
        environment="production",
        catalogue_dir=CATALOGUE,
        development_enabled=False,
        cache_root=tmp_path / "cache",
        artifact_id_secret="m1.9.3-test-secret-0123456789abcdef",
    )
    app = create_app(settings, cache_service=CacheService(settings))
    return app.test_client()


def _payload(diameter: str, length: int, representation: str) -> dict:
    return {
        "category": "headed_fastener",
        "head": "hex",
        "drive": "external_hex",
        "diameter_mm": diameter,
        "pitch_mm": PITCH[diameter],
        "length_mm": str(length),
        "thread_coverage": "full",
        "representation": representation,
        "standard": {"system": "ISO", "number": "4017", "edition": "2014", "dataset_id": "iso-4017-2014-hex-full"},
    }


def test_catalogue_and_options_expose_every_documented_length(production_client):
    catalogue = production_client.get("/api/v1/catalogue").get_json()
    family = next(item for item in catalogue["families"] if item["category"] == "headed_fastener")
    assert family["lengths_mm"] == [str(value) + ".0" for value in sorted({v for values in BOLT_LENGTHS.values() for v in values})]
    for diameter, expected in BOLT_LENGTHS.items():
        options = production_client.post(
            "/api/v1/catalogue/options",
            json={"category": "headed_fastener", "head": "hex", "drive": "external_hex", "diameter_mm": diameter},
        )
        assert options.status_code == 200
        assert options.get_json()["options"]["lengths_mm"] == [f"{value}.0" for value in expected]


def test_every_documented_length_resolves(production_client):
    for diameter, lengths in BOLT_LENGTHS.items():
        for length in lengths:
            response = production_client.post("/api/v1/resolve", json=_payload(diameter, length, "simplified"))
            assert response.status_code == 200, (diameter, length, response.get_json())
            body = response.get_json()
            assert body["standard"]["dataset_id"] == "iso-4017-2014-hex-full"
            assert body["nominal"]["length_mm"] == f"{length}.0"
            assert body["nominal"]["pitch_mm"] == str(float(PITCH[diameter]))


def test_newly_supported_m8_40_and_m10_20_resolve(production_client):
    for diameter, length in (("8", 40), ("10", 20)):
        response = production_client.post("/api/v1/resolve", json=_payload(diameter, length, "simplified"))
        assert response.status_code == 200, (diameter, length, response.get_json())


@pytest.mark.parametrize(
    ("diameter", "length"),
    [("6", 28), ("8", 28), ("10", 100), ("6", 70)],
)
def test_genuinely_unsupported_lengths_are_rejected(production_client, diameter, length):
    response = production_client.post("/api/v1/resolve", json=_payload(diameter, length, "simplified"))
    assert response.status_code in {404, 422}
    assert response.get_json()["error"]["code"] in {"invalid_combination", "no_matching_dataset"}


@pytest.mark.parametrize(
    ("diameter", "length", "representation"),
    [
        ("6", 8, "simplified"),
        ("6", 65, "visual"),
        ("8", 10, "visual"),
        ("8", 80, "simplified"),
        ("10", 16, "simplified"),
        ("10", 90, "visual"),
    ],
)
def test_extreme_lengths_generate_and_measure_from_bearing_face(
    production_client, tmp_path, diameter, length, representation
):
    payload = _payload(diameter, length, representation)
    response = production_client.post("/api/v1/generate", json=payload)
    assert response.status_code == 200, (diameter, length, response.get_json())
    body = response.get_json()
    artifact = body["artifact"]
    preview = production_client.get(artifact["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["X-Preview-Source-Sha256"] == artifact["sha256"]
    with closing(production_client.get(artifact["download_url"])) as download:
        data = download.data
    assert hashlib.sha256(data).hexdigest() == artifact["sha256"]
    step = tmp_path / f"bolt-{diameter}-{length}-{representation}.step"
    step.write_bytes(data)
    solid = import_step(step)
    assert solid.isValid() and len(solid.Solids()) == 1
    box = solid.BoundingBox()
    assert box.zmax == pytest.approx(HEAD_HEIGHT[diameter], abs=1e-4)
    assert box.zmin == pytest.approx(-float(length), abs=1e-4)
    assert box.zmax - box.zmin == pytest.approx(HEAD_HEIGHT[diameter] + length, abs=1e-4)
    assert box.xlen == pytest.approx(WAF[diameter], abs=1e-4)
