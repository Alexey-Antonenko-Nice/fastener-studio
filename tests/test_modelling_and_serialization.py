"""Explicit CAD modelling policy and unambiguous numerical serialization."""

from __future__ import annotations

import pytest

from fastener_studio.domain.classification import HeadedSelection, WasherSelection
from fastener_studio.domain.errors import (
    DatasetValidationError,
    MissingModellingDecision,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.units import parse_length_um as mm
from support.domain_fixtures import dataset_dict, fixture_catalogue, parse


def headed(diameter: str = "6.0", length: str = "20") -> HeadedSelection:
    return HeadedSelection(
        head="hex",
        drive="external_hex",
        diameter_um=mm(diameter),
        pitch_um=mm("1.0"),
        length_um=mm(length),
        thread_coverage="full",
    )


def limits_dataset(**dimension_overrides) -> dict:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {
        "min": "3.8",
        "max": "4.2",
    }
    document["sizes"][0]["dimensions"].update(dimension_overrides)
    return document


def test_cad_value_is_used_when_present() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {
        "cad": "4.1",
        "nominal": "4.0",
        "min": "3.8",
        "max": "4.2",
    }
    from fastener_studio.domain.catalogue import Catalogue

    resolved = resolve(Catalogue((parse(document),)), headed())
    dimension = resolved.dimensions["head_height"]
    assert dimension.value_um == 4100
    assert dimension.source == "cad"
    assert dimension.modelling is None


def test_nominal_value_is_used_without_cad() -> None:
    from fastener_studio.domain.catalogue import Catalogue

    resolved = resolve(Catalogue((parse(dataset_dict()),)), headed())
    dimension = resolved.dimensions["head_height"]
    assert dimension.value_um == 4000
    assert dimension.source == "nominal"
    assert dimension.modelling is None


def test_limits_only_without_policy_fails_resolution() -> None:
    from fastener_studio.domain.catalogue import Catalogue

    catalogue = Catalogue((parse(limits_dataset()),))
    with pytest.raises(MissingModellingDecision) as caught:
        resolve(catalogue, headed())
    assert caught.value.code == "missing_modelling_decision"
    assert caught.value.field == "dimensions.head_height"
    assert caught.value.details["limits"] == {"min": 3800, "max": 4200}


def test_dataset_limit_policy_applies_to_limits_only_dimensions() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head="cylindrical",
            drive="internal_hex",
            diameter_um=mm("8"),
            pitch_um=mm("1.25"),
            length_um=mm("30"),
            thread_coverage="full",
        ),
    )
    dimension = resolved.dimensions["head_height"]
    assert dimension.value_um == 5300  # midpoint of 5.0 and 5.6
    assert dimension.source == "policy"
    assert dimension.modelling == "midpoint"
    assert dimension.to_dict()["value_mm"] == "5.3"


def test_dimension_policy_overrides_the_dataset_policy() -> None:
    from fastener_studio.domain.catalogue import Catalogue

    document = limits_dataset()
    document["modelling"] = {"limit_policy": "midpoint"}
    document["sizes"][0]["dimensions"]["head_height"]["cad_policy"] = "minimum"
    resolved = resolve(Catalogue((parse(document),)), headed())
    dimension = resolved.dimensions["head_height"]
    assert dimension.value_um == 3800
    assert dimension.source == "policy"
    assert dimension.modelling == "minimum"


def test_midpoint_requires_both_limits() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {
        "min": "3.8",
        "cad_policy": "midpoint",
    }
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "both min and max" in caught.value.message


def test_cad_policy_with_nominal_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"]["cad_policy"] = "minimum"
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "neither cad nor nominal" in caught.value.message


def test_unknown_cad_policy_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {
        "min": "3.8",
        "max": "4.2",
        "cad_policy": "average",
    }
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "cad_policy must be one of" in caught.value.message


def test_cad_value_outside_limits_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {
        "cad": "4.5",
        "min": "3.8",
        "max": "4.2",
    }
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert "above the declared maximum" in caught.value.message


def test_length_serialization_is_unambiguous() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head="hex",
            drive="external_hex",
            diameter_um=mm("8"),
            pitch_um=mm("1.25"),
            length_um=mm("30"),
            thread_coverage="partial",
        ),
    )
    assert resolved.length is not None
    payload = resolved.length.to_dict()
    assert payload["nominal_um"] == 30000
    assert payload["nominal_mm"] == "30.0"
    assert payload["overall_um"] == 35300
    assert payload["overall_mm"] == "35.3"
    assert "value" not in payload and "unit" not in payload


def test_angle_serialization_is_unambiguous() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head="countersunk",
            drive="phillips",
            diameter_um=mm("6"),
            pitch_um=mm("1.0"),
            length_um=mm("20"),
            thread_coverage="full",
        ),
    )
    dimension = resolved.dimensions["countersink_angle_deg"]
    payload = dimension.to_dict()
    assert payload["kind"] == "angle"
    assert payload["value_mdeg"] == 90000
    assert payload["value_deg"] == "90.0"
    assert "value" not in payload and "unit" not in payload


def test_every_resolved_dimension_has_explicit_units() -> None:
    catalogue = fixture_catalogue()
    payload = resolve(catalogue, headed()).to_dict()
    for key, dimension in payload["dimensions"].items():
        assert "value" not in dimension, key
        assert "unit" not in dimension, key
        if dimension["kind"] == "length":
            assert "value_um" in dimension and "value_mm" in dimension, key
            assert "value_mdeg" not in dimension, key
        else:
            assert "value_mdeg" in dimension and "value_deg" in dimension, key
            assert "value_um" not in dimension, key


def test_washer_dimensions_are_lengths() -> None:
    catalogue = fixture_catalogue()
    resolved = resolve(catalogue, WasherSelection(geometry="flat", diameter_um=mm("8")))
    for dimension in resolved.dimensions.values():
        assert dimension.kind == "length"
        assert dimension.value_um is not None
