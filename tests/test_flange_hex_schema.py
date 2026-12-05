"""Synthetic smooth-flange headed-fastener dataset tests."""

from __future__ import annotations

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    ComponentCategory,
    DriveType,
    HeadGeometry,
    HeadedSelection,
    ThreadCoverage,
)
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um
DATASET = "synth-flange-hex-9090"


@pytest.fixture(scope="module")
def dataset():
    return next(d for d in load_catalogue(FIXTURE_DIR) if d.dataset_id == DATASET)


def selection(size="6", length="20", coverage=ThreadCoverage.FULL):
    return HeadedSelection(
        head=HeadGeometry.FLANGED_HEX,
        drive=DriveType.EXTERNAL_HEX,
        diameter_um=MM(size),
        pitch_um=MM("1" if size == "6" else {"4": "0.7", "10": "1.5", "12": "1.75", "16": "2"}[size]),
        length_um=MM(length),
        thread_coverage=coverage,
        standard_preference=StandardPreference("SYNTH", "9090"),
    )


def test_synthetic_flange_dataset_is_declared(dataset):
    assert dataset.standard.schema_version == "1.7"
    assert dataset.standard.dataset_revision == "2026-12-05.4"
    assert dataset.category is ComponentCategory.HEADED_FASTENER
    assert {(v.head, v.drive) for v in dataset.variants} == {
        (HeadGeometry.FLANGED_HEX, DriveType.EXTERNAL_HEX)
    }
    assert dataset.production_supported is False
    assert dataset.provenance.verification_status == "synthetic"


def test_flange_dimensions_are_required_and_resolved(dataset):
    required = {"width_across_flats", "head_height", "flange_diameter", "flange_thickness", "flange_upper_angle_deg"}
    for size in dataset.sizes:
        assert required <= set(size.dimensions)
        assert size.dimensions["flange_diameter"].nominal > size.dimensions["width_across_flats"].nominal
    resolved = resolve(load_catalogue(FIXTURE_DIR), selection())
    assert resolved.dimensions["flange_diameter"].value_um == 13000
    assert resolved.dimensions["flange_thickness"].value_um == 1200
    assert resolved.dimensions["head_height"].value_um == 6500
    assert resolved.dimensions["flange_upper_angle_deg"].value_mdeg == 20000
    assert resolved.variant.head == "flanged_hex"


def test_flange_variant_remains_ineligible_for_production_generation():
    catalogue = load_catalogue(FIXTURE_DIR)
    with pytest.raises(DatasetNotProductionEligible):
        resolve(catalogue, selection(), require_production=True)


def test_flanged_hexagon_accepts_only_external_hex_drive():
    from fastener_studio.domain.errors import SelectionError

    with pytest.raises(SelectionError):
        HeadedSelection(
            head=HeadGeometry.FLANGED_HEX,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage.FULL,
        )


def test_flange_family_is_absent_from_production_catalogue_payload():
    from fastener_studio.api.catalogue_service import catalogue_payload

    payload = catalogue_payload(load_catalogue(FIXTURE_DIR), development=False)
    assert payload["empty"] is True
    assert all(family.get("head") != "flanged_hex" for family in payload["families"])


def test_m16_wrench_size_comparison_datasets_are_independent():
    catalogue = load_catalogue(FIXTURE_DIR)
    widths = []
    for dataset_id in ("synth-flange-hex-9090", "synth-flange-hex-wrench-9091", "synth-flange-hex-wrench-9092"):
        dataset = next(d for d in catalogue if d.dataset_id == dataset_id)
        size = next(s for s in dataset.sizes if s.diameter_um == 16000)
        widths.append(size.dimensions["width_across_flats"].nominal)
        assert dataset.production_supported is False
        if dataset_id != "synth-flange-hex-9090":
            assert dataset.standard.dataset_revision == "2026-12-05.2"
    assert widths == [24000, 21000, 22000]


def test_m8_flange_bolt_fixture_is_present(dataset):
    size = next(s for s in dataset.sizes if s.diameter_um == 8000)
    assert size.pitch_um == 1250
    assert size.dimensions["width_across_flats"].nominal == 13000
    assert size.dimensions["head_height"].nominal == 8000
