"""Synthetic smooth-flange hexagonal nut schema tests."""

from __future__ import annotations

import pytest

from fastener_studio.api.catalogue_service import catalogue_payload
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import ComponentCategory, NutGeometry, NutSelection
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

MM = parse_length_um
DATASET = "synth-flange-nut-9094"


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


@pytest.fixture(scope="module")
def dataset(catalogue):
    return next(d for d in catalogue if d.dataset_id == DATASET)


def test_flange_nut_dataset_is_declared(dataset):
    assert dataset.standard.schema_version == "1.7"
    assert dataset.standard.dataset_revision == "2026-12-05.1"
    assert dataset.category is ComponentCategory.NUT
    assert {v.nut_geometry for v in dataset.variants} == {NutGeometry.FLANGED}
    assert dataset.production_supported is False
    assert dataset.provenance.verification_status == "synthetic"


def test_required_flange_nut_dimensions(dataset):
    required = {
        "width_across_flats", "nut_height", "flange_diameter",
        "flange_thickness", "flange_upper_angle_deg",
    }
    for size in dataset.sizes:
        assert required <= set(size.dimensions)
        assert size.dimensions["flange_upper_angle_deg"].nominal == 20000
    assert {s.pitch_um for s in dataset.sizes} == {700, 1000, 1500, 1250, 1750, 2000}


def test_width_across_flats_is_explicit_and_independent(dataset):
    assert {s.dimensions["width_across_flats"].nominal for s in dataset.sizes} == {
        7000, 10000, 16000, 18000, 24000,
    }
    assert all("width_across_flats" in s.dimensions for s in dataset.sizes)


def test_synthetic_flange_nuts_remain_production_ineligible(catalogue):
    with pytest.raises(DatasetNotProductionEligible):
        resolve(
            catalogue,
            NutSelection(
                geometry=NutGeometry.FLANGED,
                diameter_um=MM("6"),
                pitch_um=MM("1"),
                standard_preference=StandardPreference("SYNTH", "9094"),
            ),
            require_production=True,
        )


def test_flange_nut_is_absent_from_production_catalogue(catalogue):
    payload = catalogue_payload(catalogue, development=False)
    assert payload["empty"] is True
    assert all(family.get("nut_geometry") != "flanged" for family in payload["families"])


def test_m8_legacy_flange_nut_has_chamfer_and_entrance_dimensions(catalogue):
    dataset = next(d for d in catalogue if d.dataset_id == "synth-nut-9032")
    assert dataset.standard.dataset_revision == "2026-11-27.3"
    size = dataset.sizes[0]
    for key in (
        "nut_top_chamfer_radial", "nut_top_chamfer_axial",
        "bore_upper_entrance_diameter", "bore_upper_entrance_depth",
        "bore_lower_entrance_diameter", "bore_lower_entrance_depth",
    ):
        assert key in size.dimensions
