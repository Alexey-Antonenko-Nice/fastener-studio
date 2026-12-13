"""Synthetic fixtures stay synthetic; the production catalogue stays empty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fastener_studio.domain.classification import ComponentCategory
from support.domain_fixtures import FIXTURE_DIR, fixture_catalogue

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_DATA = PROJECT_ROOT / "data" / "datasets"
CANDIDATE_CATALOGUE = PROJECT_ROOT / "data" / "catalogue" / "candidate_standards.json"


def test_every_fixture_is_synthetic_and_internal_only() -> None:
    for dataset in fixture_catalogue():
        assert dataset.standard.system == "SYNTH"
        assert dataset.dataset_id.startswith("synth-")
        assert dataset.provenance.verification_status == "synthetic"
        assert dataset.provenance.reuse_status == "internal_only"
        assert dataset.production_supported is False
        assert dataset.production_blockers


def test_fixtures_cover_all_four_categories() -> None:
    categories = {dataset.category for dataset in fixture_catalogue()}
    assert categories == set(ComponentCategory)


def test_fixtures_demonstrate_required_coverage() -> None:
    catalogue = fixture_catalogue()
    datasets = {dataset.dataset_id: dataset for dataset in catalogue}

    headed_pairs = {
        (variant.head.value, variant.drive.value)
        for dataset in catalogue
        for variant in dataset.variants
        if variant.head is not None
    }
    assert len(headed_pairs) >= 3
    assert len({head for head, _ in headed_pairs}) >= 3

    partial_options = [
        option
        for dataset in catalogue
        for size in dataset.sizes
        for option in size.lengths
        if option.partial_thread_length_um is not None
    ]
    assert partial_options, "fixtures must demonstrate partial threading"

    assert datasets["synth-headed-9001"].pitches_um(8000) == (750, 1000, 1250)
    assert datasets["synth-headed-9002"].standard.designation == "SYNTH 9002:1987"
    head_one = datasets["synth-headed-9001"].size(8000, 1250).dimensions["head_height"].nominal
    head_two = datasets["synth-headed-9002"].size(8000, 1250).dimensions["head_height"].nominal
    assert head_one != head_two

    points = {
        variant.point.value
        for dataset in catalogue
        for variant in dataset.variants
        if variant.point is not None
    }
    assert points == {"flat", "cone", "dog", "cup"}

    nut_dimension_keys = {
        key
        for dataset in catalogue
        if dataset.category is ComponentCategory.NUT
        for size in dataset.sizes
        for key in size.dimensions
    }
    assert {"width_across_flats", "nut_height", "flange_diameter"} <= nut_dimension_keys

    washer_dimension_keys = {
        key
        for dataset in catalogue
        if dataset.category is ComponentCategory.WASHER
        for size in dataset.sizes
        for key in size.dimensions
    }
    assert {"hole_diameter", "external_diameter", "thickness"} <= washer_dimension_keys
    for dataset in catalogue:
        if dataset.category is ComponentCategory.WASHER:
            assert all(size.pitch_um is None for size in dataset.sizes)


def test_fixture_files_live_under_tests_and_are_documented_as_synthetic() -> None:
    files = sorted(FIXTURE_DIR.glob("*.json"))
    assert len(files) == 24
    for path in files:
        document = json.loads(path.read_text(encoding="utf-8"))
        description = document["provenance"]["source"]["description"].lower()
        assert "artificial" in description or "synthetic" in description


def test_production_dataset_directory_contains_the_production_slice() -> None:
    assert PRODUCTION_DATA.is_dir()
    files = sorted(PRODUCTION_DATA.glob("*.json"))
    expected = {
        "iso-4017-2014-hex-full.json": "4017",
        "iso-4032-2023-hex.json": "4032",
        "iso-7089-2000-flat.json": "7089",
        "iso-7093-1-2000-large-flat.json": "7093",
    }
    assert {path.name for path in files} == set(expected)
    for path in files:
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["standard"]["system"] == "ISO"
        assert document["standard"]["number"] == expected[path.name]
        assert document["provenance"]["publication"]["catalogue_scope"] == "production"


def test_candidate_catalogue_is_planning_only() -> None:
    document = json.loads(CANDIDATE_CATALOGUE.read_text(encoding="utf-8"))
    assert document["kind"] == "candidate_standard_catalogue"
    assert document["status"] == "planning"
    assert document["dimensional_data"] is False
    assert document["verified"] is False


def test_candidate_catalogue_has_no_dimensional_values() -> None:
    document = json.loads(CANDIDATE_CATALOGUE.read_text(encoding="utf-8"))

    def keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                yield from keys(value)
        elif isinstance(node, list):
            for item in node:
                yield from keys(item)

    assert "dimensions" not in set(keys(document))
    assert "nominal" not in set(keys(document))


def test_candidate_catalogue_lists_the_planned_families() -> None:
    categories = {
        entry["category"]
        for entry in json.loads(CANDIDATE_CATALOGUE.read_text(encoding="utf-8"))["families"]
    }
    assert categories == set(ComponentCategory)

    text = CANDIDATE_CATALOGUE.read_text(encoding="utf-8")
    for number in ("931", "933", "912", "7984", "7991", "7380-1", "7380-2", "913", "916", "934", "985", "125", "6797"):
        assert number in text


def test_candidate_catalogue_records_iso_4017_2022_and_coverage_distinctions() -> None:
    document = json.loads(CANDIDATE_CATALOGUE.read_text(encoding="utf-8"))
    first = document["planned_first_dataset"]
    assert (first["system"], first["number"], first["edition"]) == ("ISO", "4017", "2022")
    assert first["thread_coverage"] == "full"
    assert first["pitch_series"] == "coarse"
    assert "supersedes" in first["note"].lower()
    assert "2014" in first["note"]
    assert first["reference"] == "https://www.iso.org/standard/72585.html"

    hex_family = next(
        family for family in document["families"] if family["name"] == "Hexagon head screws"
    )
    entries = {
        (candidate["system"], candidate["number"]): candidate
        for candidate in hex_family["candidates"]
    }
    assert entries[("ISO", "4017")]["thread_coverage"] == "full"
    assert entries[("ISO", "4017")]["pitch_series"] == "coarse"
    assert entries[("ISO", "4014")]["thread_coverage"] == "partial"
    assert entries[("ISO", "4014")]["pitch_series"] == "coarse"
    assert entries[("ISO", "8676")]["thread_coverage"] == "full"
    assert entries[("ISO", "8676")]["pitch_series"] == "fine"
    assert entries[("ISO", "8765")]["thread_coverage"] == "partial"
    assert entries[("ISO", "8765")]["pitch_series"] == "fine"

    # Only the one official reference edition is claimed in this milestone.
    for family in document["families"]:
        for candidate in family["candidates"]:
            if candidate["system"] == "ISO" and candidate["number"] != "4017":
                assert candidate.get("edition") is None

def test_hexagonal_generator_fixture_covers_the_implemented_features() -> None:
    datasets = {dataset.dataset_id: dataset for dataset in fixture_catalogue()}
    dataset = datasets["synth-hex-9060"]
    assert dataset.standard.schema_version == "1.2"
    assert {variant.head.value for variant in dataset.variants} == {"hex"}
    assert {variant.drive.value for variant in dataset.variants} == {"external_hex"}

    keys = set()
    coverages = set()
    lengths = set()
    for size in dataset.sizes:
        keys |= set(size.dimensions)
        for option in size.lengths:
            coverages |= {coverage.value for coverage in option.coverages}
            lengths.add(option.length_um)
    assert {
        "bearing_face_diameter",
        "bearing_face_height",
        "head_chamfer_angle_deg",
        "shank_diameter",
        "transition_envelope_diameter",
        "end_chamfer_length",
        "end_chamfer_angle_deg",
    } <= keys
    assert coverages == {"full", "partial"}
    assert len({size.diameter_um for size in dataset.sizes}) >= 3
    assert len(lengths) >= 4
    assert dataset.production_supported is False
