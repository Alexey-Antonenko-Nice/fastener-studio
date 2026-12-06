"""Non-CAD schema coverage for the socket-head dimensions (schema 1.3)."""

from __future__ import annotations

from pathlib import Path

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadedSelection,
    HeadGeometry,
    ThreadCoverage,
)
from fastener_studio.domain.dataset import SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um
SOCKET_FIELDS = {
    "head_top_chamfer_radial": 500,
    "head_top_chamfer_axial": 500,
    "head_lower_chamfer_radial": 300,
    "head_lower_chamfer_axial": 300,
    "socket_entrance_chamfer_diameter": 6200,
    "socket_entrance_chamfer_depth": 400,
}


def test_schema_1_3_socket_dimensions_are_canonical_and_resolved() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    dataset = next(d for d in catalogue.datasets if d.standard.dataset_id == "synth-socket-9070")
    assert dataset.standard.schema_version == "1.3"
    assert dataset.provenance.verification_status == "synthetic"
    assert dataset.provenance.reuse_status == "internal_only"

    size = next(s for s in dataset.sizes if s.diameter_um == 6000 and s.pitch_um == 1000)
    for key, expected_um in SOCKET_FIELDS.items():
        dimension = size.dimensions[key]
        assert dimension.nominal == expected_um

    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6.0"),
            pitch_um=MM("1.0"),
            length_um=MM("30"),
            thread_coverage=ThreadCoverage("partial"),
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )
    payload = resolved.to_dict()["dimensions"]
    for key, expected_um in SOCKET_FIELDS.items():
        assert payload[key]["value_um"] == expected_um
        assert payload[key]["kind"] == "length"
        assert payload[key]["value_mm"] == f"{expected_um / 1000:.1f}"


def test_schema_1_2_1_3_and_1_4_are_accepted() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    versions = {
        dataset.standard.dataset_id: dataset.standard.schema_version
        for dataset in catalogue.datasets
    }
    assert versions["synth-hex-9060"] == "1.2"
    assert versions["synth-socket-9070"] == "1.3"
    assert SCHEMA_VERSION == "1.8"
    assert SUPPORTED_SCHEMA_VERSIONS == frozenset({"1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"})
