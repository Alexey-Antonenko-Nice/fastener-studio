"""Variant-specific and length-specific dimensions (schema 1.1)."""

from __future__ import annotations

import pytest

from fastener_studio.domain.classification import HeadedSelection, StandardPreference
from fastener_studio.domain.errors import DatasetValidationError, InvalidCombination
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.units import parse_length_um as mm
from support.domain_fixtures import dataset_dict, fixture_catalogue, parse


def selection_9050(drive: str, *, diameter: str = "6.0", length: str = "20") -> HeadedSelection:
    pitch = "1.0" if diameter == "6.0" else "1.25"
    return HeadedSelection(
        head="cylindrical",
        drive=drive,
        diameter_um=mm(diameter),
        pitch_um=mm(pitch),
        length_um=mm(length),
        thread_coverage="full",
        standard_preference=StandardPreference("SYNTH", "9050"),
    )


def two_variant_document() -> dict:
    document = dataset_dict()
    document["variants"] = [
        {"head": "countersunk", "drive": "slotted"},
        {"head": "countersunk", "drive": "phillips"},
    ]
    document["sizes"][0]["dimensions"] = {
        "head_diameter": {"nominal": "12.0"},
        "head_height": {"nominal": "3.0"},
        "countersink_angle_deg": {"nominal": "90.0"},
    }
    return document


def test_variant_specific_dimensions_resolve_for_the_exact_variant() -> None:
    catalogue = fixture_catalogue()
    internal = resolve(catalogue, selection_9050("internal_hex"))
    hexalobular = resolve(catalogue, selection_9050("hexalobular"))

    assert internal.variant.drive == "internal_hex"
    assert hexalobular.variant.drive == "hexalobular"
    assert internal.dimensions["drive_recess_across_flats"].value_um == 5000
    assert hexalobular.dimensions["drive_recess_across_flats"].value_um == 6000
    assert internal.dimensions["drive_recess_depth"].value_um == 3000
    assert hexalobular.dimensions["drive_recess_depth"].value_um == 3500


def test_variant_dimensions_do_not_leak_between_variants() -> None:
    catalogue = fixture_catalogue()
    flat = next(
        dataset for dataset in catalogue if dataset.dataset_id == "synth-set-screw-9020"
    )
    cone_variant = flat.variants[1]
    dog_variant = flat.variants[2]
    size = flat.size(4000, 700)
    assert size is not None

    cone_dims = flat.effective_dimensions(size, cone_variant, 8000)
    dog_dims = flat.effective_dimensions(size, dog_variant, 8000)
    assert "point_angle_deg" in cone_dims
    assert "point_angle_deg" not in dog_dims
    assert "point_length" in dog_dims
    assert "point_length" not in cone_dims


def test_variant_dependent_size_availability() -> None:
    catalogue = fixture_catalogue()
    assert resolve(catalogue, selection_9050("internal_hex", diameter="8.0", length="30")).variant.drive == "internal_hex"

    with pytest.raises(InvalidCombination) as caught:
        resolve(catalogue, selection_9050("hexalobular", diameter="8.0", length="30"))
    assert caught.value.details["available_variants"] == ["cylindrical/internal_hex"]


def test_variant_dependent_length_availability() -> None:
    catalogue = fixture_catalogue()
    assert resolve(catalogue, selection_9050("internal_hex", length="25")).thread is not None

    with pytest.raises(InvalidCombination) as caught:
        resolve(catalogue, selection_9050("hexalobular", length="25"))
    assert caught.value.details["available_variants"] == ["cylindrical/internal_hex"]


def test_length_specific_dimension_applies_only_to_that_length() -> None:
    catalogue = fixture_catalogue()
    at_20 = resolve(catalogue, selection_9050("internal_hex", length="20"))
    at_30 = resolve(catalogue, selection_9050("hexalobular", length="30"))
    assert at_20.dimensions["thread_runout"].value_um == 1500
    assert "thread_runout" not in at_30.dimensions


def test_common_dimension_not_applicable_to_a_variant_is_rejected() -> None:
    document = two_variant_document()
    document["sizes"][0]["dimensions"]["drive_recess_width"] = {"nominal": "1.0"}
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert caught.value.field == "sizes[0]"
    assert "do not apply" in caught.value.message


def test_variant_override_must_reference_a_declared_variant() -> None:
    document = dataset_dict()
    document["sizes"][0]["variant_dimensions"] = [
        {
            "variant": {"head": "pan", "drive": "phillips"},
            "dimensions": {"head_diameter": {"nominal": "8.0"}},
        }
    ]
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "does not declare" in caught.value.message


def test_duplicate_variant_override_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["variant_dimensions"] = [
        {"variant": {"head": "hex", "drive": "external_hex"}, "dimensions": {"head_height": {"nominal": "4.0"}}},
        {"variant": {"head": "hex", "drive": "external_hex"}, "dimensions": {"head_height": {"nominal": "4.1"}}},
    ]
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "duplicate variant override" in caught.value.message


def test_ambiguous_variant_and_length_override_is_rejected() -> None:
    document = two_variant_document()
    document["sizes"][0]["variant_dimensions"] = [
        {
            "variant": {"head": "countersunk", "drive": "slotted"},
            "dimensions": {"head_height": {"nominal": "3.1"}},
        }
    ]
    document["sizes"][0]["lengths"][0]["dimensions"] = {"head_height": {"nominal": "3.2"}}
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "ambiguous override" in caught.value.message


def test_required_dimension_is_validated_per_variant() -> None:
    document = two_variant_document()
    del document["sizes"][0]["dimensions"]["head_height"]
    document["sizes"][0]["variant_dimensions"] = [
        {
            "variant": {"head": "countersunk", "drive": "slotted"},
            "dimensions": {"head_height": {"nominal": "3.0"}},
        }
    ]
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert caught.value.field == "sizes[0]"
    assert "phillips/slotted" not in caught.value.message  # variant label is head/drive
    assert "countersunk/phillips" in caught.value.message


def test_length_variants_must_belong_to_the_size() -> None:
    document = two_variant_document()
    document["sizes"][0]["variants"] = [{"head": "countersunk", "drive": "slotted"}]
    document["sizes"][0]["lengths"][0]["variants"] = [
        {"head": "countersunk", "drive": "phillips"}
    ]
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "outside this size" in caught.value.message


def test_resolution_checks_variant_dimensions_again() -> None:
    # A dataset object can be constructed without the parser; resolution must still
    # refuse to produce a definition missing a required variant dimension.
    from dataclasses import replace

    from fastener_studio.domain.catalogue import Catalogue

    original = next(
        dataset for dataset in fixture_catalogue() if dataset.dataset_id == "synth-headed-9050"
    )
    size = original.size(6000, 1000)
    assert size is not None
    stripped = replace(
        size,
        dimensions={key: value for key, value in size.dimensions.items() if key != "head_height"},
        variant_overrides=(),
    )
    damaged = replace(
        original, sizes=tuple(stripped if entry is size else entry for entry in original.sizes)
    )
    with pytest.raises(Exception) as caught:
        resolve(Catalogue((damaged,)), selection_9050("internal_hex"))
    assert "head_height" in str(caught.value)


def test_explicit_variant_identity_is_required_for_multiple_forms() -> None:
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
    from fastener_studio.domain.catalogue import Catalogue
    from fastener_studio.domain.classification import WasherSelection
    from fastener_studio.domain.errors import AmbiguousStandard

    catalogue = Catalogue((parse(document),))
    with pytest.raises(AmbiguousStandard):
        resolve(catalogue, WasherSelection(geometry="flat", diameter_um=mm("8")))
    resolved = resolve(
        catalogue, WasherSelection(geometry="flat", diameter_um=mm("8"), form="B")
    )
    assert resolved.variant.form == "B"
