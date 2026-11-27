"""Standard identity: structure, separation from classification and ordering."""

from __future__ import annotations

import pytest

from fastener_studio.domain.standards import (
    StandardIdentity,
    StandardIdentityError,
    StandardPreference,
    preference_sort_key,
)


def identity(**overrides):
    values = {
        "system": "ISO",
        "number": "4017",
        "part": None,
        "edition": "2014",
        "form": None,
        "dataset_id": "iso-4017-2014",
        "schema_version": "1.0",
        "dataset_revision": "2026-11-27.1",
    }
    values.update(overrides)
    return StandardIdentity(**values)


def test_designation_and_key() -> None:
    standard = identity()
    assert standard.designation == "ISO 4017:2014"
    assert standard.key == ("ISO", "4017", None)
    assert identity(number="7380", part="1", edition="2011").designation == "ISO 7380-1:2011"


def test_system_is_normalised_to_upper_case() -> None:
    assert StandardIdentity(
        system="iso",
        number="4017",
        edition="2014",
        dataset_id="iso-4017-2014",
        schema_version="1.0",
        dataset_revision="r1",
    ).system == "ISO"


def test_identity_has_no_fastener_classification_fields() -> None:
    standard = identity()
    for attribute in ("head", "drive", "category", "point", "geometry"):
        assert not hasattr(standard, attribute)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("system", "XX"),
        ("number", "abc"),
        ("part", "!!"),
        ("edition", ""),
        ("form", "with space"),
        ("dataset_id", "Bad-ID"),
        ("schema_version", "1"),
        ("dataset_revision", ""),
    ],
)
def test_invalid_identity_fields_are_rejected(field: str, value: str) -> None:
    with pytest.raises(StandardIdentityError):
        identity(**{field: value})


def test_preference_matches_exactly() -> None:
    standard = identity()
    assert standard.matches(StandardPreference("iso", "4017"))
    assert not standard.matches(StandardPreference("DIN", "4017"))
    assert not standard.matches(StandardPreference("ISO", "4014"))
    assert not standard.matches(StandardPreference("ISO", "7380", "1"))


def test_preference_rejects_invalid_values() -> None:
    with pytest.raises(StandardIdentityError):
        StandardPreference(system="XX", number="4017")
    with pytest.raises(StandardIdentityError):
        StandardPreference(system="ISO", number="not-a-number")


def test_default_preference_puts_iso_first_and_is_deterministic() -> None:
    din = identity(system="DIN", number="933", edition="1987", dataset_id="din-933-1987")
    iso = identity(number="4017", dataset_id="iso-4017-2014")
    synth = identity(system="SYNTH", number="9001", edition="2019", dataset_id="synth-9001")
    ordered = sorted([synth, din, iso], key=preference_sort_key)
    assert [standard.system for standard in ordered] == ["ISO", "DIN", "SYNTH"]
    assert sorted([synth, din, iso], key=preference_sort_key) == sorted(
        [synth, din, iso], key=preference_sort_key
    )
