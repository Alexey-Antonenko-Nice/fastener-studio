"""Development API and real-worker integration for button head forms."""

from __future__ import annotations

from pathlib import Path

import pytest

from fastener_studio.api.catalogue_service import (
    catalogue_payload,
    options_payload,
    selection_payload,
    selection_supported,
)
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService, cache_identity
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection, HeadGeometry, DriveType, ThreadCoverage
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import import_step
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


def app_for(tmp_path: Path, development: bool = True):
    settings = Settings(
        environment="test",
        catalogue_dir=FIXTURE_DIR,
        development_enabled=development,
        cache_root=tmp_path,
        cache_max_bytes=100_000_000,
        artifact_id_secret="test-secret-0123456789abcdef",
    )
    return create_app(settings, cache_service=CacheService(settings))


BUTTON = {
    "category": "headed_fastener",
    "head": "button",
    "drive": "internal_hex",
    "diameter_mm": "6",
    "pitch_mm": "1",
    "length_mm": "20",
    "thread_coverage": "full",
    "representation": "simplified",
    "standard": {"system": "SYNTH", "number": "9095"},
}
FLANGED = {
    "category": "headed_fastener",
    "head": "flanged_button",
    "drive": "internal_hex",
    "diameter_mm": "6",
    "pitch_mm": "1",
    "length_mm": "20",
    "thread_coverage": "full",
    "representation": "visual",
    "standard": {"system": "SYNTH", "number": "9096"},
}


def test_development_catalogue_exposes_button_forms_and_production_does_not():
    cat = load_catalogue(FIXTURE_DIR)
    payload = catalogue_payload(cat, development=True)
    heads = {family.get("head") for family in payload["families"]}
    assert "button" in heads and "flanged_button" in heads
    ids = {standard["dataset_id"] for standard in payload["standards"]}
    assert {"synth-button-9095", "synth-flanged-button-9096"} <= ids
    production = catalogue_payload(cat, development=False)
    assert production["empty"] is True
    assert production["families"] == []


def test_button_options_and_variant_validation():
    cat = load_catalogue(FIXTURE_DIR)
    button = options_payload(cat, {"category": "headed_fastener", "head": "button", "drive": "internal_hex"}, development=True)
    assert button["available"] is True
    assert button["options"]["heads"] == ["button"]
    assert "12.0" in button["options"]["diameters_mm"]
    flanged = options_payload(cat, {"category": "headed_fastener", "head": "flanged_button", "drive": "internal_hex"}, development=True)
    assert flanged["options"]["heads"] == ["flanged_button"]
    assert "12.0" in flanged["options"]["diameters_mm"]
    button_selection, _ = selection_payload(BUTTON)
    flanged_selection, _ = selection_payload(FLANGED)
    assert selection_supported(button_selection)
    assert selection_supported(flanged_selection)
    with pytest.raises(Exception):
        selection_payload({**BUTTON, "drive": "hexalobular"})


def test_resolved_button_dimensions_are_decimal_strings_and_semantically_distinct(tmp_path: Path):
    client = app_for(tmp_path).test_client()
    button = client.post("/api/v1/resolve", json=BUTTON)
    assert button.status_code == 200
    body = button.get_json()
    assert body["classification"]["head"] == "button"
    assert body["dimensions"]["head_diameter"]["value_mm"] == "10.5"
    assert body["dimensions"]["head_height"]["value_mm"] == "3.5"
    assert body["dimensions"]["button_rim_height"]["value_mm"] == "0.5"
    assert body["dimensions"]["head_top_plateau_diameter"]["value_mm"] == "6.2"
    assert body["dimensions"]["drive_recess_across_flats"]["value_mm"] == "4.0"
    assert "flange_diameter" not in body["dimensions"]

    flanged = client.post("/api/v1/resolve", json=FLANGED)
    assert flanged.status_code == 200
    fbody = flanged.get_json()
    assert fbody["classification"]["head"] == "flanged_button"
    assert fbody["dimensions"]["head_diameter"]["value_mm"] == "10.5"
    assert fbody["dimensions"]["head_height"]["value_mm"] == "3.3"
    assert fbody["dimensions"]["flange_diameter"]["value_mm"] == "14.5"
    assert fbody["dimensions"]["flange_thickness"]["value_mm"] == "1.2"


def test_real_button_and_flanged_generation_download_and_warm_cache(tmp_path: Path):
    app = app_for(tmp_path)
    client = app.test_client()
    seen = {}
    for label, payload, expected_head in (
        ("button", BUTTON, "button"),
        ("flanged", FLANGED, "flanged_button"),
    ):
        response = client.post("/api/v1/generate", json=payload)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["cache"]["hit"] is False
        assert body["classification"]["head"] == expected_head
        assert body["measurements"]["volume_mm3"] > 0
        download = client.get(body["artifact"]["download_url"])
        assert download.status_code == 200
        target = tmp_path / f"{label}.step"
        target.write_bytes(download.data)
        imported = import_step(target)
        assert len(imported.Solids()) == 1
        assert imported.isValid()
        assert sum(1 for face in imported.Faces() if face.geomType() == "REVOLUTION") == 1
        second = client.post("/api/v1/generate", json=payload)
        assert second.status_code == 200
        assert second.get_json()["cache"]["hit"] is True
        assert second.get_json()["artifact"]["sha256"] == body["artifact"]["sha256"]
        seen[label] = body["artifact"]["sha256"]
    assert seen["button"] != seen["flanged"]


def test_production_rejects_button_generation_before_worker(tmp_path: Path):
    app = app_for(tmp_path, development=False)
    client = app.test_client()
    assert client.post("/api/v1/generate", json=BUTTON).status_code in {403, 404}


def test_button_cache_identities_are_distinct():
    cat = load_catalogue(FIXTURE_DIR)
    MM = parse_length_um

    def resolved(head, standard):
        return resolve(
            cat,
            HeadedSelection(
                head=head,
                drive=DriveType.INTERNAL_HEX,
                diameter_um=MM("6"),
                pitch_um=MM("1"),
                length_um=MM("20"),
                thread_coverage=ThreadCoverage.FULL,
                standard_preference=StandardPreference("SYNTH", standard),
            ),
        )

    key = lambda fastener, representation="simplified": cache_identity(
        fastener, {"thread_representation": representation}, "development"
    )[0]
    button = resolved(HeadGeometry.BUTTON, "9095")
    flanged = resolved(HeadGeometry.FLANGED_BUTTON, "9096")
    cylindrical = resolved(HeadGeometry.CYLINDRICAL, "9070")
    assert len({key(button), key(flanged), key(cylindrical)}) == 3
    assert key(button, "simplified") != key(button, "visual")
