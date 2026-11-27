"""Standard preference identity, ambiguity and production eligibility gates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import Catalogue, load_catalogue
from fastener_studio.domain.classification import (
    HeadedSelection,
    StandardPreference,
    WasherSelection,
)
from fastener_studio.domain.dataset import load_dataset_file
from fastener_studio.domain.errors import (
    AmbiguousStandard,
    DatasetNotProductionEligible,
    DatasetValidationError,
    NoMatchingDataset,
    StandardNotAvailable,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.units import parse_length_um as mm
from support.domain_fixtures import dataset_dict, parse, production_eligible

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def headed(**kwargs) -> HeadedSelection:
    return HeadedSelection(
        head="hex",
        drive="external_hex",
        diameter_um=mm("6"),
        pitch_um=mm("1.0"),
        length_um=mm("20"),
        thread_coverage="full",
        **kwargs,
    )


def edition_document(edition: str, dataset_id: str, head_height: str) -> dict:
    document = dataset_dict()
    document["standard"]["edition"] = edition
    document["dataset_id"] = dataset_id
    document["sizes"][0]["dimensions"]["head_height"] = {"nominal": head_height}
    return document


def catalogue_of(*documents: dict) -> Catalogue:
    return Catalogue.from_iterable(parse(document) for document in documents)


# --------------------------------------------------------------------------- #
# Preference identity
# --------------------------------------------------------------------------- #


def test_edition_specific_preference_selects_that_edition() -> None:
    catalogue = catalogue_of(
        edition_document("2020", "synth-edition-2020", "4.0"),
        edition_document("2021", "synth-edition-2021", "4.2"),
    )
    resolved = resolve(
        catalogue,
        headed(standard_preference=StandardPreference("SYNTH", "9000", edition="2021")),
    )
    assert resolved.standard.edition == "2021"
    assert resolved.dimensions["head_height"].value_um == 4200


def test_incomplete_preference_matching_two_editions_is_ambiguous() -> None:
    catalogue = catalogue_of(
        edition_document("2020", "synth-edition-2020", "4.0"),
        edition_document("2021", "synth-edition-2021", "4.2"),
    )
    with pytest.raises(AmbiguousStandard) as caught:
        resolve(catalogue, headed(standard_preference=StandardPreference("SYNTH", "9000")))
    assert caught.value.details["requested"] == "SYNTH 9000"
    editions = {candidate["edition"] for candidate in caught.value.details["candidates"]}
    assert editions == {"2020", "2021"}


def test_unknown_edition_is_not_substituted() -> None:
    catalogue = catalogue_of(edition_document("2020", "synth-edition-2020", "4.0"))
    with pytest.raises(StandardNotAvailable):
        resolve(
            catalogue,
            headed(standard_preference=StandardPreference("SYNTH", "9000", edition="1999")),
        )


def test_dataset_identifier_disambiguates_same_edition() -> None:
    catalogue = catalogue_of(
        edition_document("2020", "synth-a", "4.0"),
        edition_document("2020", "synth-b", "4.4"),
    )
    with pytest.raises(AmbiguousStandard):
        resolve(catalogue, headed(standard_preference=StandardPreference("SYNTH", "9000")))
    resolved = resolve(
        catalogue,
        headed(standard_preference=StandardPreference("SYNTH", "9000", dataset_id="synth-b")),
    )
    assert resolved.standard.dataset_id == "synth-b"
    assert resolved.dimensions["head_height"].value_um == 4400


def test_default_preference_does_not_choose_between_editions() -> None:
    catalogue = catalogue_of(
        edition_document("2020", "synth-edition-2020", "4.0"),
        edition_document("2021", "synth-edition-2021", "4.2"),
    )
    with pytest.raises(AmbiguousStandard) as caught:
        resolve(catalogue, headed())
    assert caught.value.details["requested"] in {"SYNTH 9000", "SYNTH 9000:2020 or SYNTH 9000:2021"}


def test_form_specific_preference_resolves_washer_form() -> None:
    document = dataset_dict()
    document["category"] = "washer"
    document["variants"] = [
        {"geometry": "flat", "form": "A"},
        {"geometry": "flat", "form": "B"},
    ]
    document["sizes"] = [
        {
            "diameter": "8.0",
            "dimensions": {
                "hole_diameter": {"nominal": "8.4"},
                "external_diameter": {"nominal": "16.0"},
                "thickness": {"nominal": "1.6"},
            },
        }
    ]
    document.pop("thread")
    document.pop("rules")
    document["dataset_id"] = "synth-washer-forms"

    catalogue = Catalogue((parse(document),))
    resolved = resolve(
        catalogue,
        WasherSelection(geometry="flat", diameter_um=mm("8"), form="A"),
    )
    assert resolved.variant.form == "A"
    with pytest.raises(AmbiguousStandard):
        resolve(catalogue, WasherSelection(geometry="flat", diameter_um=mm("8")))


# --------------------------------------------------------------------------- #
# Production eligibility
# --------------------------------------------------------------------------- #


def test_synth_identity_can_never_be_production_eligible() -> None:
    document = dataset_dict()
    document["provenance"]["verification"] = {
        "status": "verified",
        "date": "2026-11-27",
        "verifier": "someone",
    }
    document["provenance"]["publication"] = {"reuse_status": "permitted"}
    dataset = parse(document)
    assert dataset.production_supported is False
    assert any("SYNTH" in blocker for blocker in dataset.production_blockers)


def test_synth_identity_is_reported_as_ineligible_in_a_resolution() -> None:
    catalogue = catalogue_of(dataset_dict())
    resolved = resolve(catalogue, headed())
    assert resolved.production_supported is False
    assert resolved.provenance.verification_status == "synthetic"
    assert resolved.warnings


def test_production_loader_structurally_rejects_synthetic_datasets(tmp_path: Path) -> None:
    path = tmp_path / "synth.json"
    path.write_text(json.dumps(dataset_dict()), encoding="utf-8")
    with pytest.raises(DatasetValidationError) as caught:
        load_catalogue(tmp_path, production=True)
    assert "Synthetic dataset" in caught.value.message


def test_production_loader_accepts_a_non_synthetic_dataset(tmp_path: Path) -> None:
    path = tmp_path / "eligible.json"
    path.write_text(json.dumps(production_eligible(dataset_dict())), encoding="utf-8")
    catalogue = load_catalogue(tmp_path, production=True)
    assert len(catalogue) == 1
    assert catalogue.production_datasets()[0].standard.system == "ISO"


def test_explicit_ineligible_dataset_does_not_fall_back() -> None:
    ineligible = parse(dataset_dict())
    eligible = parse(production_eligible(dataset_dict()))
    catalogue = Catalogue.from_iterable([ineligible, eligible])

    with pytest.raises(DatasetNotProductionEligible) as caught:
        resolve(
            catalogue,
            headed(standard_preference=StandardPreference("SYNTH", "9000")),
            require_production=True,
        )
    assert caught.value.dataset_id == "synth-test-9000"
    assert caught.value.details["blockers"]


def test_default_preference_with_production_requirement_skips_ineligible() -> None:
    ineligible = parse(dataset_dict())
    eligible = parse(production_eligible(dataset_dict()))
    catalogue = Catalogue.from_iterable([ineligible, eligible])

    resolved = resolve(catalogue, headed(), require_production=True)
    assert resolved.standard.system == "ISO"
    assert resolved.production_supported is True


def test_only_ineligible_datasets_produce_a_blocked_report() -> None:
    catalogue = catalogue_of(dataset_dict())
    with pytest.raises(NoMatchingDataset) as caught:
        resolve(catalogue, headed(), require_production=True)
    assert caught.value.details["blocked_datasets"][0]["dataset_id"] == "synth-test-9000"


def test_planning_catalogue_cannot_be_loaded_as_a_dataset() -> None:
    with pytest.raises(DatasetValidationError) as caught:
        load_dataset_file(PROJECT_ROOT / "data" / "catalogue" / "candidate_standards.json")
    assert caught.value.field in {"schema_version", "dataset"}
