"""M1.9.2 M8/M10 production catalogue coverage and STEP checks."""
from __future__ import annotations

import hashlib
import math
from contextlib import closing
from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService
from fastener_studio.config import Settings
from fastener_studio.export.step import import_step
from fastener_studio.geometry.validation import inner_section_extents

pytestmark = pytest.mark.cad
ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "datasets"


@pytest.fixture
def production_client(tmp_path):
    settings = Settings(
        environment="production",
        catalogue_dir=CATALOGUE,
        development_enabled=False,
        cache_root=tmp_path / "cache",
        artifact_id_secret="m1.9.2-test-secret-0123456789abcdef",
    )
    app = create_app(settings, cache_service=CacheService(settings))
    return app.test_client()


def test_catalogue_exposes_only_declared_m8_m10_combinations(production_client):
    client = production_client
    catalogue = client.get("/api/v1/catalogue").get_json()
    by_category = {item["category"]: item for item in catalogue["families"]}
    for category in ("headed_fastener", "nut", "washer"):
        assert by_category[category]["diameters_mm"] == ["6.0", "8.0", "10.0"]
    assert by_category["headed_fastener"]["lengths_mm"] == ["8.0", "10.0", "12.0", "14.0", "16.0", "18.0", "20.0", "22.0", "25.0", "28.0", "30.0", "35.0", "40.0", "45.0", "50.0", "55.0", "60.0", "65.0", "70.0", "75.0", "80.0", "90.0"]

    expected = {
        ("headed_fastener", "6"): ("1.0", ["8.0", "10.0", "12.0", "14.0", "16.0", "18.0", "20.0", "22.0", "25.0", "30.0", "35.0", "40.0", "45.0", "50.0", "55.0", "60.0", "65.0"], "iso-4017-2014-hex-full"),
        ("headed_fastener", "8"): ("1.25", ["10.0", "12.0", "14.0", "16.0", "18.0", "20.0", "22.0", "25.0", "30.0", "35.0", "40.0", "45.0", "50.0", "55.0", "60.0", "65.0", "70.0", "80.0"], "iso-4017-2014-hex-full"),
        ("headed_fastener", "10"): ("1.5", ["16.0", "18.0", "20.0", "22.0", "25.0", "28.0", "30.0", "35.0", "40.0", "45.0", "50.0", "55.0", "60.0", "65.0", "70.0", "75.0", "80.0", "90.0"], "iso-4017-2014-hex-full"),
        ("nut", "8"): ("1.25", [], "iso-4032-2023-hex"),
        ("nut", "10"): ("1.5", [], "iso-4032-2023-hex"),
        ("washer", "8"): (None, [], "iso-7089-2000-flat"),
        ("washer", "10"): (None, [], "iso-7089-2000-flat"),
    }
    for (category, diameter), (pitch, lengths, dataset_id) in expected.items():
        variant = {
            "headed_fastener": {"head": "hex", "drive": "external_hex"},
            "nut": {"nut_geometry": "hex"},
            "washer": {"washer_geometry": "flat"},
        }[category]
        payload = {"category": category, **variant, "diameter_mm": diameter}
        options = client.post("/api/v1/catalogue/options", json=payload)
        assert options.status_code == 200, payload
        body = options.get_json()
        assert body["options"]["lengths_mm"] == lengths
        if pitch is None:
            assert body["options"]["pitches_mm"] == []
        else:
            assert body["options"]["pitches_mm"] == [pitch]
        assert [item["dataset_id"] for item in body["standards"]] == [dataset_id]


@pytest.mark.parametrize(
    ("category", "variant", "diameter", "pitch", "length", "dataset_id", "waf", "height", "bore"),
    [
        ("headed_fastener", {"head": "hex", "drive": "external_hex"}, "8", "1.25", "20",
         "iso-4017-2014-hex-full", 13.0, 5.3, None),
        ("headed_fastener", {"head": "hex", "drive": "external_hex"}, "10", "1.5", "30",
         "iso-4017-2014-hex-full", 16.0, 6.4, None),
        ("nut", {"nut_geometry": "hex"}, "8", "1.25", None,
         "iso-4032-2023-hex", 13.0, 6.8, 8.0 - 5.0 * math.sqrt(3.0) / 8.0 * 1.25),
        ("nut", {"nut_geometry": "hex"}, "10", "1.5", None,
         "iso-4032-2023-hex", 16.0, 8.4, 10.0 - 5.0 * math.sqrt(3.0) / 8.0 * 1.5),
        ("washer", {"washer_geometry": "flat"}, "8", None, None,
         "iso-7089-2000-flat", 16.0, 1.6, 8.4),
        ("washer", {"washer_geometry": "flat"}, "10", None, None,
         "iso-7089-2000-flat", 20.0, 2.0, 10.5),
    ],
)
def test_m8_m10_parts_generate_round_trip_and_match_source_dimensions(
    production_client, tmp_path, category, variant, diameter, pitch, length,
    dataset_id, waf, height, bore,
):
    client = production_client
    payload = {"category": category, **variant, "diameter_mm": diameter}
    if pitch is not None:
        payload["pitch_mm"] = pitch
    if length is not None:
        payload["length_mm"] = length
        payload["thread_coverage"] = "full"
        payload["representation"] = "visual"
    elif category == "nut":
        payload["representation"] = "simplified"
    else:
        payload["representation"] = "not_applicable"

    resolved = client.post("/api/v1/resolve", json=payload)
    assert resolved.status_code == 200, resolved.get_json()
    assert resolved.get_json()["production_supported"] is True
    assert resolved.get_json()["standard"]["dataset_id"] == dataset_id

    response = client.post("/api/v1/generate", json=payload)
    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    artifact = body["artifact"]
    assert body["production_supported"] is True if "production_supported" in body else True
    preview = client.get(artifact["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["X-Preview-Source-Sha256"] == artifact["sha256"]
    with closing(client.get(artifact["download_url"])) as download:
        assert download.status_code == 200
        data = download.data
    assert len(data) == artifact["bytes"]
    assert hashlib.sha256(data).hexdigest() == artifact["sha256"]

    step = tmp_path / f"{category}-{diameter}.step"
    step.write_bytes(data)
    solid = import_step(step)
    assert solid.isValid() and len(solid.Solids()) == 1
    box = solid.BoundingBox()
    assert box.xlen == pytest.approx(waf, abs=1e-4)
    assert box.zlen == pytest.approx((float(length) if length else 0.0) + height, abs=1e-4)
    if bore is not None:
        section_z = 0.4 if category == "nut" else height / 2.0
        section = inner_section_extents(solid, section_z)
        assert section is not None
        assert section["xlen"] == pytest.approx(bore, abs=0.006)


@pytest.mark.parametrize(
    ("diameter", "pitch", "length"),
    [("6", "1.0", "28"), ("8", "1.25", "28"), ("10", "1.5", "100")],
)
def test_undeclared_bolt_combinations_are_rejected(production_client, diameter, pitch, length):
    response = production_client.post(
        "/api/v1/resolve",
        json={
            "category": "headed_fastener",
            "head": "hex",
            "drive": "external_hex",
            "diameter_mm": diameter,
            "pitch_mm": pitch,
            "length_mm": length,
            "thread_coverage": "full",
            "standard": {"system": "ISO", "number": "4017", "edition": "2014"},
        },
    )
    assert response.status_code in {404, 422}
    assert response.get_json()["error"]["code"] in {"invalid_combination", "no_matching_dataset"}
