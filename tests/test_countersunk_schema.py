"""Non-CAD schema coverage for the countersunk fixture."""

from __future__ import annotations
from pathlib import Path
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection, HeadGeometry, DriveType, ThreadCoverage
from fastener_studio.domain.dataset import SCHEMA_VERSION
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR

def test_countersunk_schema_and_dimensions() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    dataset = next(d for d in catalogue.datasets if d.standard.dataset_id == "synth-countersunk-9077")
    assert dataset.standard.schema_version == "1.6"
    assert SCHEMA_VERSION == "1.8"
    assert {v.drive for v in dataset.variants} == {DriveType.SLOTTED, DriveType.PHILLIPS, DriveType.POZIDRIV, DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}
    assert dataset.provenance.verification_status == "synthetic"
    keys = {key for size in dataset.sizes for key in size.dimensions}
    keys |= {key for size in dataset.sizes for variant in size.variant_overrides for key in variant.dimensions}
    assert {"head_diameter", "head_height", "countersink_angle_deg", "head_junction_diameter"} <= keys
    assert {"drive_recess_width", "drive_recess_depth", "drive_recess_diameter", "drive_recess_across_flats"} <= keys

def test_countersunk_resolution_keeps_including_head_length_and_pitch() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    r = resolve(catalogue, HeadedSelection(head=HeadGeometry.COUNTERSUNK, drive=DriveType.SLOTTED, diameter_um=parse_length_um("6"), pitch_um=parse_length_um("1"), length_um=parse_length_um("20"), thread_coverage=ThreadCoverage("full"), standard_preference=StandardPreference("SYNTH","9077")))
    assert r.length is not None and r.length.reference == "including_head"
    assert r.length.nominal_um == 20_000
    assert r.thread is not None and r.thread.pitch_um == 1_000
    assert r.dimensions["head_junction_diameter"].value_um == 6_000
