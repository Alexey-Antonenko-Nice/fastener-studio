"""Smooth-flange catalogue, resolution, cache and real-worker integration tests."""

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
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    NutGeometry,
    NutSelection,
    ThreadCoverage,
)
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import import_step
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um


def catalogue():
    return load_catalogue(FIXTURE_DIR)


def bolt_selection():
    return HeadedSelection(
        head=HeadGeometry.FLANGED_HEX,
        drive=DriveType.EXTERNAL_HEX,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9090"),
    )


def nut_selection():
    return NutSelection(
        geometry=NutGeometry.FLANGED,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        standard_preference=StandardPreference("SYNTH", "9094"),
    )


def test_development_catalogue_exposes_flange_variants_and_production_does_not():
    cat = catalogue()
    dev = catalogue_payload(cat, development=True)
    heads = {family.get("head") for family in dev["families"]}
    nut_forms = {family.get("nut_geometry") for family in dev["families"]}
    assert "flanged_hex" in heads
    assert "flanged" in nut_forms
    assert any(standard["dataset_id"] == "synth-flange-hex-9090" for standard in dev["standards"])
    assert any(standard["dataset_id"] == "synth-flange-nut-9094" for standard in dev["standards"])
    prod = catalogue_payload(cat, development=False)
    assert prod["empty"] is True
    assert prod["families"] == []


def test_flange_options_and_selection_are_variant_specific():
    cat = catalogue()
    options = options_payload(
        cat,
        {"category": "headed_fastener", "head": "flanged_hex", "drive": "external_hex"},
        development=True,
    )
    assert options["available"] is True
    assert options["options"]["heads"] == ["flanged_hex"]
    assert "16.0" in options["options"]["diameters_mm"]
    nut_options = options_payload(
        cat, {"category": "nut", "nut_geometry": "flanged"}, development=True
    )
    assert nut_options["options"]["nut_forms"] == ["flanged"]
    assert "1.25" in nut_options["options"]["pitches_mm"]

    bolt, representation = selection_payload(
        {
            "category": "headed_fastener",
            "head": "flanged_hex",
            "drive": "external_hex",
            "diameter_mm": "6",
            "pitch_mm": "1",
            "length_mm": "20",
            "thread_coverage": "full",
            "representation": "simplified",
            "standard": {"system": "SYNTH", "number": "9090"},
        }
    )
    nut, _ = selection_payload(
        {
            "category": "nut",
            "nut_geometry": "flanged",
            "diameter_mm": "6",
            "pitch_mm": "1",
            "representation": "simplified",
            "standard": {"system": "SYNTH", "number": "9094"},
        }
    )
    assert representation == "simplified"
    assert selection_supported(bolt) and selection_supported(nut)


def test_flange_resolution_uses_explicit_standard_and_dimensions():
    cat = catalogue()
    bolt = resolve(cat, bolt_selection())
    nut = resolve(cat, nut_selection())
    assert bolt.variant.head == "flanged_hex"
    assert bolt.standard.dataset_id == "synth-flange-hex-9090"
    assert bolt.dimensions["width_across_flats"].value_um == 10000
    assert bolt.dimensions["head_height"].value_um == 6500
    assert bolt.dimensions["flange_diameter"].value_um == 13000
    assert bolt.dimensions["flange_thickness"].value_um == 1200
    assert bolt.dimensions["flange_upper_angle_deg"].value_mdeg == 20000
    assert nut.variant.nut_geometry == "flanged"
    assert nut.standard.dataset_id == "synth-flange-nut-9094"
    assert nut.dimensions["nut_height"].value_um == 8000
    assert nut.dimensions["flange_diameter"].value_um == 14500


def test_flange_does_not_accidentally_resolve_as_ordinary_hex():
    cat = catalogue()
    ordinary = HeadedSelection(
        head=HeadGeometry.HEX,
        drive=DriveType.EXTERNAL_HEX,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9060"),
    )
    assert resolve(cat, ordinary).standard.dataset_id == "synth-hex-9060"
    with pytest.raises(Exception):
        resolve(
            cat,
            HeadedSelection(
                head=HeadGeometry.FLANGED_HEX,
                drive=DriveType.EXTERNAL_HEX,
                diameter_um=MM("6"),
                pitch_um=MM("1"),
                length_um=MM("20"),
                thread_coverage=ThreadCoverage.FULL,
                standard_preference=StandardPreference("SYNTH", "9060"),
            ),
        )


def test_cache_identity_separates_standard_and_flange_variants():
    cat = catalogue()
    flange_bolt = resolve(cat, bolt_selection())
    standard_bolt = resolve(
        cat,
        HeadedSelection(
            head=HeadGeometry.HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )
    flange_nut = resolve(cat, nut_selection())
    normal_nut = resolve(
        cat,
        NutSelection(
            geometry=NutGeometry.HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            standard_preference=StandardPreference("SYNTH", "9076"),
        ),
    )
    key = lambda resolved: cache_identity(
        resolved, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT
    )[0]
    assert key(flange_bolt) != key(standard_bolt)
    assert key(flange_nut) != key(normal_nut)
    assert key(flange_bolt) != key(flange_nut)


@pytest.mark.cad
def test_real_api_flange_generation_download_and_warm_cache(tmp_path: Path):
    settings = Settings(
        environment="test",
        catalogue_dir=FIXTURE_DIR,
        development_enabled=True,
        cache_root=tmp_path,
        cache_max_bytes=100_000_000,
        artifact_id_secret="test-secret-0123456789abcdef",
    )
    app = create_app(settings, cache_service=CacheService(settings))
    client = app.test_client()
    flange_bolt = {
        "category": "headed_fastener",
        "head": "flanged_hex",
        "drive": "external_hex",
        "diameter_mm": "6",
        "pitch_mm": "1",
        "length_mm": "20",
        "thread_coverage": "full",
        "representation": "simplified",
        "standard": {"system": "SYNTH", "number": "9090"},
    }
    resolved_response = client.post("/api/v1/resolve", json=flange_bolt)
    assert resolved_response.status_code == 200
    resolved_body = resolved_response.get_json()
    assert resolved_body["classification"]["head"] == "flanged_hex"
    assert resolved_body["dimensions"]["flange_diameter"]["value_mm"] == "13.0"
    assert resolved_body["dimensions"]["head_height"]["value_mm"] == "6.5"
    response = client.post("/api/v1/generate", json=flange_bolt)
    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    assert body["cache"]["hit"] is False
    assert body["classification"]["head"] == "flanged_hex"
    download = client.get(body["artifact"]["download_url"])
    assert download.status_code == 200
    target = tmp_path / "flange.step"
    target.write_bytes(download.data)
    solid = import_step(target)
    assert len(solid.Solids()) == 1 and solid.isValid()

    second = client.post("/api/v1/generate", json=flange_bolt)
    assert second.status_code == 200
    assert second.get_json()["cache"]["hit"] is True
    assert second.get_json()["artifact"]["sha256"] == body["artifact"]["sha256"]

    flange_nut = {
        "category": "nut",
        "nut_geometry": "flanged",
        "diameter_mm": "8",
        "pitch_mm": "1.25",
        "representation": "visual",
        "standard": {"system": "SYNTH", "number": "9032"},
    }
    nut_resolution = client.post("/api/v1/resolve", json=flange_nut)
    assert nut_resolution.status_code == 200
    nut_body = nut_resolution.get_json()
    assert nut_body["classification"]["nut_geometry"] == "flanged"
    assert nut_body["selection"]["geometry"] == "flanged"
    assert nut_body["dimensions"]["width_across_flats"]["value_mm"] == "13.0"
    assert nut_body["dimensions"]["flange_diameter"]["value_mm"] == "17.0"
    nut_response = client.post("/api/v1/generate", json=flange_nut)
    assert nut_response.status_code == 200, nut_response.get_json()
    assert nut_response.get_json()["classification"]["nut_geometry"] == "flanged"
    nut_download = client.get(nut_response.get_json()["artifact"]["download_url"])
    assert nut_download.status_code == 200
