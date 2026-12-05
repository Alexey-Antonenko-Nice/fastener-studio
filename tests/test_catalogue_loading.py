"""Catalogue loading: deterministic order, duplicate detection and filtering."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import Catalogue, load_catalogue
from fastener_studio.domain.classification import ComponentCategory
from fastener_studio.domain.errors import DatasetValidationError
from support.domain_fixtures import FIXTURE_DIR, fixture_catalogue


def test_fixture_catalogue_loads_all_datasets_in_order() -> None:
    catalogue = fixture_catalogue()
    assert len(catalogue) == 21
    assert list(catalogue.dataset_ids) == sorted(catalogue.dataset_ids)
    assert catalogue.dataset_ids[0] == "synth-countersunk-9077"


def test_catalogue_groups_by_category() -> None:
    catalogue = fixture_catalogue()
    counts = {
        category: len(catalogue.by_category(category)) for category in ComponentCategory
    }
    assert counts == {
        ComponentCategory.HEADED_FASTENER: 11,
        ComponentCategory.SET_SCREW: 3,
        ComponentCategory.NUT: 4,
        ComponentCategory.WASHER: 3,
    }


def test_no_fixture_is_production_eligible() -> None:
    catalogue = fixture_catalogue()
    assert catalogue.production_datasets() == ()
    assert all(not dataset.production_supported for dataset in catalogue)


def test_empty_directory_is_a_valid_empty_catalogue(tmp_path: Path) -> None:
    catalogue = load_catalogue(tmp_path)
    assert len(catalogue) == 0
    assert catalogue.dataset_ids == ()


def test_missing_directory_is_reported(tmp_path: Path) -> None:
    with pytest.raises(DatasetValidationError) as caught:
        load_catalogue(tmp_path / "missing")
    assert caught.value.field == "catalogue"


def test_non_json_files_are_ignored(tmp_path: Path) -> None:
    shutil.copy(FIXTURE_DIR / "synth-headed-9001.json", tmp_path / "dataset.json")
    (tmp_path / "notes.txt").write_text("not a dataset", encoding="utf-8")
    catalogue = load_catalogue(tmp_path)
    assert len(catalogue) == 1


def test_duplicate_dataset_ids_across_files_are_rejected(tmp_path: Path) -> None:
    shutil.copy(FIXTURE_DIR / "synth-headed-9001.json", tmp_path / "a.json")
    shutil.copy(FIXTURE_DIR / "synth-headed-9001.json", tmp_path / "b.json")
    with pytest.raises(DatasetValidationError) as caught:
        load_catalogue(tmp_path)
    error = caught.value
    assert error.dataset_id == "synth-headed-9001"
    assert len(error.details["files"]) == 2


def test_catalogue_rejects_duplicate_ids_in_memory() -> None:
    dataset = next(iter(fixture_catalogue()))
    with pytest.raises(DatasetValidationError):
        Catalogue((dataset, dataset))


def test_catalogue_find_filters_by_classification() -> None:
    catalogue = fixture_catalogue()
    hex_headed = catalogue.find(category=ComponentCategory.HEADED_FASTENER, head="hex")
    assert [dataset.dataset_id for dataset in hex_headed] == [
        "synth-headed-9001",
        "synth-headed-9002",
        "synth-hex-9060",
    ]
    assert catalogue.find(category=ComponentCategory.NUT, head="hex") == ()
