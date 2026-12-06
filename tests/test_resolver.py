"""Standard resolution over synthetic datasets (no CadQuery involved)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fastener_studio.domain.catalogue import Catalogue, load_catalogue
from fastener_studio.domain.classification import (
    HeadedSelection,
    NutSelection,
    SetScrewSelection,
    StandardPreference,
    WasherSelection,
)
from fastener_studio.domain.errors import (
    AmbiguousStandard,
    InvalidCombination,
    MissingDimension,
    NoMatchingDataset,
    StandardNotAvailable,
)
from fastener_studio.domain.resolver import (
    available_diameters,
    available_lengths,
    available_pitches,
    available_standards,
    matching_datasets,
    resolve,
)
from fastener_studio.domain.units import parse_length_um as mm
from support.domain_fixtures import (
    dataset_dict,
    fixture_catalogue,
    parse,
    production_eligible,
)


def headed(
    *,
    head: str = "hex",
    drive: str = "external_hex",
    diameter: str = "8.0",
    pitch: str = "1.25",
    length: str = "30",
    coverage: str = "full",
    standard: StandardPreference | None = None,
    threaded: str | None = None,
) -> HeadedSelection:
    return HeadedSelection(
        head=head,
        drive=drive,
        diameter_um=mm(diameter),
        pitch_um=mm(pitch),
        length_um=mm(length),
        thread_coverage=coverage,
        standard_preference=standard,
        threaded_length_um=mm(threaded) if threaded is not None else None,
    )


# --------------------------------------------------------------------------- #
# Enumeration
# --------------------------------------------------------------------------- #


def test_matching_datasets_respects_classification() -> None:
    catalogue = fixture_catalogue()
    hex_datasets = matching_datasets(
        catalogue, category="headed_fastener", head="hex", drive="external_hex"
    )
    assert [dataset.dataset_id for dataset in hex_datasets] == [
        "synth-headed-9001",
        "synth-headed-9002",
        "synth-hex-9060",
    ]
    socket_datasets = matching_datasets(
        catalogue, category="headed_fastener", head="cylindrical", drive="internal_hex"
    )
    assert [dataset.dataset_id for dataset in socket_datasets] == [
        "synth-headed-9010",
        "synth-headed-9050",
        "synth-socket-9070",
    ]


def test_available_diameters_and_pitches() -> None:
    catalogue = fixture_catalogue()
    assert available_diameters(
        catalogue, category="headed_fastener", head="hex", drive="external_hex"
    ) == (4000, 5000, 6000, 8000, 10000)
    assert available_pitches(
        catalogue,
        category="headed_fastener",
        diameter_um=mm("8"),
        head="hex",
        drive="external_hex",
    ) == (750, 1000, 1250)


def test_available_lengths_depend_on_diameter_and_coverage() -> None:
    catalogue = fixture_catalogue()
    variant = {"head": "hex", "drive": "external_hex"}
    assert available_lengths(
        catalogue, category="headed_fastener", diameter_um=mm("6"), pitch_um=mm("1.0"), **variant
    ) == (20000, 25000, 30000, 35000, 40000)
    assert available_lengths(
        catalogue,
        category="headed_fastener",
        diameter_um=mm("6"),
        pitch_um=mm("1.0"),
        coverage="partial",
        **variant,
    ) == (25000, 30000, 40000)
    assert available_lengths(
        catalogue, category="headed_fastener", diameter_um=mm("8"), pitch_um=mm("1.25"), **variant
    ) == (25000, 30000, 40000)


def test_available_standards_are_deterministically_ordered() -> None:
    catalogue = fixture_catalogue()
    standards = available_standards(catalogue, category="headed_fastener")
    assert [standard.designation for standard in standards] == [
        "SYNTH 9001:2019",
        "SYNTH 9002:1987",
        "SYNTH 9010:2020",
        "SYNTH 9011:2021",
        "SYNTH 9050:2022",
        "SYNTH 9060:2026",
        "SYNTH 9070:2026",
        "SYNTH 9077:2026",
        "SYNTH 9090:2026",
        "SYNTH 9091:2026",
        "SYNTH 9092:2026",
        "SYNTH 9095:2026",
        "SYNTH 9096:2026",
    ]


# --------------------------------------------------------------------------- #
# Default preference and explicit selection
# --------------------------------------------------------------------------- #


def test_default_preference_resolves_to_the_first_eligible_dataset() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, headed(length="25"))

    assert resolved.standard.designation == "SYNTH 9001:2019"
    assert resolved.trace.basis == "default_preference"
    assert resolved.trace.considered_dataset_ids == ("synth-headed-9001",)
    assert resolved.dimensions["head_height"].value_um == 5300


def test_default_preference_falls_back_when_the_preferred_dataset_lacks_the_length() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, headed(diameter="6.0", pitch="1.0", length="35"))

    assert resolved.standard.designation == "SYNTH 9002:1987"
    assert resolved.trace.considered_dataset_ids == (
        "synth-headed-9001",
        "synth-headed-9002",
    )


def test_explicit_standard_selects_that_dataset_and_its_dimensions() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(
        catalogue,
        headed(
            pitch="1.25",
            length="40",
            coverage="partial",
            standard=StandardPreference("SYNTH", "9002"),
        ),
    )
    assert resolved.standard.designation == "SYNTH 9002:1987"
    assert resolved.trace.basis == "explicit_standard"
    assert resolved.dimensions["head_height"].value_um == 5600
    assert resolved.thread is not None and resolved.thread.threaded_length_um == 24000


def test_explicit_standard_is_never_silently_substituted() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(StandardNotAvailable) as caught:
        resolve(
            catalogue,
            headed(diameter="6.0", length="20", standard=StandardPreference("DIN", "933")),
        )
    error = caught.value
    assert error.code == "standard_not_available"
    assert error.field == "standard_preference"
    assert "DIN 933" in error.message
    assert "SYNTH 9001:2019" in error.details["available"]


def test_explicit_standard_with_unsupported_combination_does_not_fall_back() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(InvalidCombination) as caught:
        resolve(
            catalogue,
            headed(
                diameter="6.0",
                pitch="0.75",
                length="20",
                standard=StandardPreference("SYNTH", "9002"),
            ),
        )
    error = caught.value
    assert error.dataset_id == "synth-headed-9002"
    assert error.code == "invalid_combination"


def test_ambiguous_editions_are_refused() -> None:
    first = dataset_dict()
    first["dataset_id"] = "synth-a"
    first["standard"]["edition"] = "2020"
    second = dataset_dict()
    second["dataset_id"] = "synth-b"
    second["standard"]["edition"] = "2021"
    catalogue = Catalogue.from_iterable([parse(first), parse(second)])

    with pytest.raises(AmbiguousStandard) as caught:
        resolve(catalogue, headed(length="20", standard=StandardPreference("SYNTH", "9000")))
    assert caught.value.code == "ambiguous_standard"
    assert len(caught.value.details["candidates"]) == 2


# --------------------------------------------------------------------------- #
# Invalid combinations
# --------------------------------------------------------------------------- #


def test_unknown_pitch_is_a_documented_invalid_combination() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(InvalidCombination) as caught:
        resolve(catalogue, headed(pitch="0.5"))
    assert caught.value.code == "invalid_combination"
    assert caught.value.details["available"]["pitches_um"] == (750, 1000, 1250)
    assert len(caught.value.details["attempts"]) == 3


def test_unknown_length_is_a_documented_invalid_combination() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(InvalidCombination) as caught:
        resolve(catalogue, headed(length="33"))
    assert caught.value.code == "invalid_combination"
    assert 30000 in caught.value.details["available"]["lengths_um"]


def test_unavailable_thread_coverage_is_rejected() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(InvalidCombination) as caught:
        resolve(
            catalogue,
            headed(
                pitch="1.25",
                length="25",
                coverage="partial",
                standard=StandardPreference("SYNTH", "9001"),
            ),
        )
    assert caught.value.field == "thread_coverage"
    assert caught.value.details["available_coverages"] == ["full"]


def test_unknown_classification_is_not_a_missing_standard() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(NoMatchingDataset) as caught:
        resolve(catalogue, headed(head="pan", drive="slotted", length="20"))
    assert caught.value.code == "no_matching_dataset"


def test_missing_dimension_cannot_produce_a_resolved_definition() -> None:
    original = next(
        dataset for dataset in fixture_catalogue() if dataset.dataset_id == "synth-headed-9001"
    )
    size = original.size(8000, 1250)
    assert size is not None
    stripped = replace(
        size, dimensions={key: value for key, value in size.dimensions.items() if key != "head_height"}
    )
    damaged = replace(
        original, sizes=tuple(stripped if entry is size else entry for entry in original.sizes)
    )
    with pytest.raises(MissingDimension) as caught:
        resolve(Catalogue((damaged,)), headed(pitch="1.25", length="30"))
    assert caught.value.dataset_id == "synth-headed-9001"
    assert caught.value.details["missing"] == ["head_height"]


# --------------------------------------------------------------------------- #
# Resolved model
# --------------------------------------------------------------------------- #


def test_resolved_model_records_standard_dimensions_and_provenance() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, headed(pitch="1.25", length="30", coverage="partial"))

    assert resolved.category.value == "headed_fastener"
    assert resolved.standard.dataset_id == "synth-headed-9001"
    assert resolved.standard.schema_version == "1.2"
    assert resolved.selection["diameter_um"] == 8000
    assert resolved.dimensions["width_across_flats"].source == "nominal"
    assert resolved.dimensions["width_across_flats"].value_um == 13000
    assert resolved.production_supported is False
    assert "synthetic" in resolved.production_blockers[0]
    assert resolved.warnings
    assert resolved.thread is not None
    assert resolved.thread.coverage == "partial"
    assert resolved.thread.threaded_length_um == 16000


def test_resolved_definition_is_json_serialisable() -> None:
    import json

    catalogue = fixture_catalogue()
    payload = resolve(catalogue, headed(length="25")).to_dict()
    text = json.dumps(payload)
    restored = json.loads(text)
    assert restored["standard"]["designation"] == "SYNTH 9001:2019"
    assert restored["length"]["nominal_mm"] == "25.0"


def test_selection_values_are_never_changed() -> None:
    catalogue = fixture_catalogue()
    selection = headed(pitch="1.25", length="40", coverage="partial", threaded="22")
    resolved = resolve(catalogue, selection)
    assert resolved.thread is not None
    assert resolved.thread.diameter_um == selection.diameter_um
    assert resolved.thread.pitch_um == selection.pitch_um
    assert resolved.length is not None
    assert resolved.length.nominal_um == selection.length_um


def test_omitted_partial_threaded_length_is_ambiguous_across_candidates() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(AmbiguousStandard) as caught:
        resolve(catalogue, headed(pitch="1.25", length="40", coverage="partial"))
    candidates = caught.value.details["candidates"]
    assert {candidate["threaded_length_mm"] for candidate in candidates} == {"22.0", "24.0"}
    assert caught.value.field == "threaded_length_mm"


def test_overall_length_derivation_is_explicit() -> None:
    catalogue = fixture_catalogue()

    bearing_face = resolve(catalogue, headed(pitch="1.25", length="30"))
    assert bearing_face.length is not None
    assert bearing_face.length.reference == "from_bearing_face"
    assert bearing_face.length.overall_um == 30000 + 5300
    assert bearing_face.length.overall_source == "derived_bearing_face_plus_head_height"

    including_head = resolve(
        catalogue, headed(head="countersunk", drive="phillips", diameter="6.0", pitch="1.0", length="20")
    )
    assert including_head.length is not None
    assert including_head.length.reference == "including_head"
    assert including_head.length.overall_um == 20000
    assert including_head.length.overall_source == "nominal_includes_head"


def test_resolution_is_deterministic() -> None:
    catalogue = fixture_catalogue()
    first = resolve(catalogue, headed(pitch="1.25", length="30")).to_dict()
    second = resolve(catalogue, headed(pitch="1.25", length="30")).to_dict()
    assert first == second


# --------------------------------------------------------------------------- #
# Categories
# --------------------------------------------------------------------------- #


def test_set_screw_point_variants_resolve() -> None:
    catalogue = fixture_catalogue()
    for point, drive in (("flat", "internal_hex"), ("cone", "internal_hex"), ("dog", "slotted"), ("cup", "internal_hex")):
        resolved = resolve(
            catalogue,
            SetScrewSelection(
                point=point,
                drive=drive,
                diameter_um=mm("5"),
                pitch_um=mm("0.8"),
                length_um=mm("10"),
            ),
        )
        assert resolved.standard.designation == "SYNTH 9020:2018"
        assert resolved.length is not None and resolved.length.reference == "overall"
        assert resolved.thread is not None and resolved.thread.coverage == "full"


def test_nut_resolution_uses_nut_dimensions_and_full_thread() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, NutSelection(geometry="flanged", diameter_um=mm("8"), pitch_um=mm("1.25")))
    assert resolved.standard.designation == "SYNTH 9032:2021"
    assert resolved.dimensions["flange_diameter"].value_um == 17000
    assert resolved.dimensions["nut_height"].value_um == 8000
    assert resolved.length is None
    assert resolved.thread is not None and resolved.thread.coverage == "full"
    assert resolved.thread.threaded_length_um is None


def test_washer_resolution_has_no_thread_or_pitch() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, WasherSelection(geometry="split_spring", diameter_um=mm("8")))
    assert resolved.standard.designation == "SYNTH 9041:2020"
    assert resolved.thread is None
    assert resolved.length is None
    assert resolved.dimensions["hole_diameter"].value_um == 8200
    assert resolved.dimensions["hole_diameter"].value_um > 8000


def test_missing_nut_size_is_reported_with_available_diameters() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(InvalidCombination) as caught:
        resolve(catalogue, NutSelection(geometry="hex", diameter_um=mm("14"), pitch_um=mm("2.0")))
    assert caught.value.details["available"]["diameters_um"] == (3000, 4000, 5000, 6000, 8000, 10000, 12000)


# --------------------------------------------------------------------------- #
# Production eligibility
# --------------------------------------------------------------------------- #


def test_require_production_rejects_synthetic_datasets() -> None:
    catalogue = fixture_catalogue()
    with pytest.raises(NoMatchingDataset) as caught:
        resolve(catalogue, headed(length="25"), require_production=True)
    blocked = caught.value.details["blocked_datasets"]
    assert blocked[0]["dataset_id"] == "synth-headed-9001"
    assert any("synthetic" in blocker for blocker in blocked[0]["blockers"])


def test_require_production_accepts_a_verified_permitted_dataset() -> None:
    catalogue = Catalogue((parse(production_eligible(dataset_dict())),))
    resolved = resolve(
        catalogue, headed(diameter="6.0", pitch="1.0", length="20"), require_production=True
    )
    assert resolved.production_supported is True
    assert resolved.production_blockers == ()
    assert all("not production-eligible" not in warning for warning in resolved.warnings)


def test_resolved_contract_carries_variant_provenance_grade_and_modelling() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(
        catalogue,
        headed(
            head="cylindrical",
            drive="internal_hex",
            diameter="8.0",
            pitch="1.25",
            length="30",
            standard=StandardPreference("SYNTH", "9050"),
        ),
    )
    payload = resolved.to_dict()

    assert payload["variant"] == {
        "head": "cylindrical",
        "drive": "internal_hex",
    }
    assert payload["product_grade"] == "A"
    assert payload["provenance"]["verification_status"] == "synthetic"
    assert payload["provenance"]["reuse_status"] == "internal_only"
    assert payload["thread"]["tolerance_class"] == "6g"
    assert payload["thread"]["nominal_major_diameter_um"] == 8000
    assert payload["thread"]["coverage"] == "full"

    head_height = payload["dimensions"]["head_height"]
    assert head_height["source"] == "policy"
    assert head_height["modelling"] == "midpoint"
    assert head_height["value_um"] == 5300
    assert head_height["value_mm"] == "5.3"


def test_exact_threaded_length_selects_between_distinct_partial_candidates() -> None:
    import copy

    catalogue = fixture_catalogue()
    document = copy.deepcopy(dataset_dict())
    document["dataset_id"] = "synth-headed-9099"
    document["standard"]["number"] = "9099"
    document["dataset_revision"] = "test-1"
    for size in document["sizes"]:
        for option in size.get("lengths", []):
            if option.get("length") == "30" and option.get("threaded_length") == "15":
                option["threaded_length"] = "18"
    catalogue = Catalogue((*tuple(catalogue), parse(document)))
    base = headed(diameter="6.0", pitch="1.0", length="30", coverage="partial")
    with pytest.raises(AmbiguousStandard) as caught:
        resolve(catalogue, base)
    assert {c["threaded_length_mm"] for c in caught.value.details["candidates"]} == {"15.0", "18.0"}
    selected_15 = resolve(catalogue, replace(base, threaded_length_um=mm("15")))
    selected_18 = resolve(catalogue, replace(base, threaded_length_um=mm("18")))
    assert selected_15.standard.number != "9099"
    assert selected_18.standard.number == "9099"
    assert selected_15.thread.threaded_length_um == 15000
    assert selected_18.thread.threaded_length_um == 18000
    with pytest.raises(InvalidCombination):
        resolve(catalogue, replace(base, threaded_length_um=mm("19")))
