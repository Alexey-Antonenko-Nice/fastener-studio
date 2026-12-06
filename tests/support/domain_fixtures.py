"""Shared fixtures for domain tests: synthetic datasets and a small builder."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastener_studio.domain.catalogue import Catalogue, load_catalogue
from fastener_studio.domain.dataset import dataset_from_mapping
from fastener_studio.domain.units import parse_length_um

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "datasets"


def mm(value: object) -> int:
    """Millimetres to canonical micrometres."""

    return parse_length_um(value)


@lru_cache(maxsize=1)
def fixture_catalogue() -> Catalogue:
    return load_catalogue(FIXTURE_DIR)


def catalogue_with_scope(scope: str) -> Catalogue:
    """Load every fixture in an isolated test catalogue with one exposure scope.

    This is for legacy/ambiguity/thread-length API tests that must exercise
    datasets which are deliberately test-only in the real application.  It does
    not alter the fixture files or the real application scope policy.
    """

    datasets = tuple(
        replace(dataset, provenance=replace(dataset.provenance, catalogue_scope=scope))
        for dataset in fixture_catalogue()
    )
    return Catalogue(datasets)


def legacy_development_catalogue() -> Catalogue:
    return catalogue_with_scope("development")


def dataset_dict() -> dict[str, Any]:
    """A minimal valid headed dataset (schema 1.2), safe to mutate in a test."""

    return {
        "schema_version": "1.2",
        "dataset_id": "synth-test-9000",
        "dataset_revision": "2026-11-27.1",
        "standard": {
            "system": "SYNTH",
            "number": "9000",
            "part": None,
            "edition": "2020",
            "form": None,
        },
        "category": "headed_fastener",
        "units": "mm",
        "thread": {"series": "metric", "direction": "right", "tolerance_class": "6g"},
        "variants": [{"head": "hex", "drive": "external_hex"}],
        "sizes": [
            {
                "diameter": "6.0",
                "pitch": "1.0",
                "dimensions": {
                    "width_across_flats": {"nominal": "10.0", "min": "9.78", "max": "10.0"},
                    "head_height": {"nominal": "4.0"},
                    "shank_diameter": {"nominal": "6.0"},
                },
                "lengths": [
                    {"length": "20", "thread_coverage": ["full"]},
                    {
                        "length": "30",
                        "thread_coverage": ["full", "partial"],
                        "threaded_length": "15",
                    },
                ],
            }
        ],
        "rules": {
            "length_reference": "from_bearing_face",
            "thread_coverage": ["full", "partial"],
            "partial_thread_length_source": "dataset",
            "length_availability_source": "dataset",
        },
        "provenance": {
            "source": {"id": "unit-test", "description": "inline fixture"},
            "verification": {"status": "synthetic"},
            "publication": {"reuse_status": "internal_only"},
        },
    }


def parse(document: dict[str, Any]) -> Any:
    return dataset_from_mapping(deepcopy(document))


def production_eligible(document: dict[str, Any]) -> dict[str, Any]:
    """Mark an inline fixture verified and permitted (test-only helper).

    The identity is switched to ISO 99999 — a number that does not exist — because
    a SYNTH identity is structurally barred from production eligibility. This
    inline object is never written to disk and is not a real standard.
    """

    eligible = deepcopy(document)
    eligible["standard"]["system"] = "ISO"
    eligible["standard"]["number"] = "99999"
    eligible["dataset_id"] = "test-eligible-99999"
    eligible["provenance"]["verification"] = {
        "status": "verified",
        "date": "2026-11-27",
        "verifier": "test-suite",
    }
    eligible["provenance"]["publication"] = {"reuse_status": "permitted", "catalogue_scope": "production"}
    eligible["provenance"]["source"] = {
        "id": "unit-test-eligible",
        "description": "Inline test fixture for the eligibility gate, not engineering data.",
    }
    return eligible
