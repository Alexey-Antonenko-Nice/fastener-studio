"""Non-CAD coverage for washer dimensions and normal/large variants."""

from __future__ import annotations

from pathlib import Path

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import WasherSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um


def test_synthetic_washer_dataset_has_normal_and_large_variants() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    dataset = next(d for d in catalogue.datasets if d.standard.dataset_id == "synth-washer-9075")
    assert dataset.standard.schema_version == "1.3"
    assert {v.washer_geometry for v in dataset.variants} == {"flat", "large_flat"}
    assert dataset.provenance.verification_status == "synthetic"
    assert len(dataset.sizes) == 7


def test_washer_resolution_uses_canonical_dimensions_and_no_thread() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    normal = resolve(
        catalogue,
        WasherSelection(
            geometry="flat",
            diameter_um=MM("6"),
            form="A",
            standard_preference=StandardPreference("SYNTH", "9075"),
        ),
    )
    large = resolve(
        catalogue,
        WasherSelection(
            geometry="large_flat",
            diameter_um=MM("6"),
            form="A",
            standard_preference=StandardPreference("SYNTH", "9075"),
        ),
    )
    assert normal.thread is None and large.thread is None
    assert normal.dimensions["hole_diameter"].value_um == 6_600
    assert normal.dimensions["external_diameter"].value_um == 12_000
    assert large.dimensions["external_diameter"].value_um == 18_000
    assert normal.dimensions["thickness"].value_um == 1_600
    assert large.dimensions["thickness"].value_um == 1_800
    assert normal.selection["diameter_um"] == 6_000
    assert normal.to_dict()["dimensions"]["hole_diameter"]["value_mm"] == "6.6"
