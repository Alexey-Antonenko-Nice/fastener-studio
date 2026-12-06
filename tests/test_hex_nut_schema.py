"""Non-CAD schema coverage for hexagonal nut dimensions (schema 1.4)."""

from __future__ import annotations

from pathlib import Path

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import NutSelection
from fastener_studio.domain.dataset import SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um


def test_schema_1_4_nut_dataset_and_dimensions() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    dataset = next(d for d in catalogue.datasets if d.standard.dataset_id == "synth-nut-9076")
    assert dataset.standard.schema_version == "1.4"
    assert {v.nut_geometry for v in dataset.variants} == {"hex", "thin_hex"}
    assert dataset.provenance.verification_status == "synthetic"
    size = next(s for s in dataset.sizes if s.diameter_um == 6000 and s.pitch_um == 1000)
    assert size.dimensions["width_across_flats"].nominal == 10_000
    assert size.dimensions["nut_height"].nominal == 5_000
    assert size.dimensions["bore_upper_entrance_diameter"].nominal == 6_800


def test_schema_versions_1_2_1_3_1_4_are_accepted() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    versions = {d.standard.dataset_id: d.standard.schema_version for d in catalogue.datasets}
    assert versions["synth-hex-9060"] == "1.2"
    assert versions["synth-socket-9070"] == "1.3"
    assert versions["synth-nut-9076"] == "1.4"
    assert SCHEMA_VERSION == "1.8"
    assert SUPPORTED_SCHEMA_VERSIONS == frozenset({"1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"})


def test_nut_resolution_has_normal_and_thin_heights() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    normal = resolve(catalogue, NutSelection(geometry="hex", diameter_um=MM("6"), pitch_um=MM("1.0"), standard_preference=StandardPreference("SYNTH", "9076")))
    thin = resolve(catalogue, NutSelection(geometry="thin_hex", diameter_um=MM("6"), pitch_um=MM("1.0"), standard_preference=StandardPreference("SYNTH", "9076")))
    assert normal.thread is not None and thin.thread is not None
    assert normal.dimensions["nut_height"].value_um == 5_000
    assert thin.dimensions["nut_height"].value_um == 3_000
    assert normal.dimensions["width_across_flats"].value_um == 10_000
