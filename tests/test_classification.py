"""Classification identifiers, compatibility rules and selection models."""

from __future__ import annotations

import pytest

from fastener_studio.domain.classification import (
    HEAD_DRIVE_COMPATIBILITY,
    SET_SCREW_DRIVES,
    ComponentCategory,
    DriveType,
    HeadedSelection,
    HeadGeometry,
    LengthReference,
    NutGeometry,
    NutSelection,
    PointGeometry,
    SetScrewSelection,
    StandardPreference,
    ThreadCoverage,
    WasherGeometry,
    WasherSelection,
    check_head_drive,
    selection_to_mapping,
)
from fastener_studio.domain.errors import SelectionError


def test_component_category_identifiers_are_stable() -> None:
    assert {member.value for member in ComponentCategory} == {
        "headed_fastener",
        "set_screw",
        "nut",
        "washer",
    }


def test_head_identifiers_are_stable() -> None:
    assert {member.value for member in HeadGeometry} == {
        "hex",
        "cylindrical",
        "cheese",
        "low_cylindrical",
        "countersunk",
        "raised_countersunk",
        "flanged_hex",
        "button",
        "flanged_button",
        "pan",
    }


def test_drive_point_and_geometry_identifiers_are_stable() -> None:
    assert {member.value for member in DriveType} == {
        "external_hex",
        "internal_hex",
        "slotted",
        "phillips",
        "pozidriv",
        "hexalobular",
    }
    assert {member.value for member in PointGeometry} == {"flat", "cone", "dog", "cup"}
    assert {member.value for member in NutGeometry} == {
        "hex",
        "thin_hex",
        "nylon_insert_lock",
        "all_metal_lock",
        "flanged",
        "cap",
        "coupling",
        "wing",
        "weld",
    }
    assert {member.value for member in WasherGeometry} == {
        "flat",
        "small_flat",
        "large_flat",
        "split_spring",
        "conical_spring",
        "toothed",
    }


def test_future_component_types_are_not_implemented() -> None:
    identifiers = {member.value for member in ComponentCategory}
    assert "pin" not in identifiers
    assert "retaining_ring" not in identifiers


def test_head_drive_compatibility_is_conservative_and_complete() -> None:
    assert set(HEAD_DRIVE_COMPATIBILITY) == set(HeadGeometry)
    assert HEAD_DRIVE_COMPATIBILITY[HeadGeometry.HEX] == {DriveType.EXTERNAL_HEX}
    assert DriveType.SLOTTED in HEAD_DRIVE_COMPATIBILITY[HeadGeometry.CHEESE]
    assert DriveType.INTERNAL_HEX not in HEAD_DRIVE_COMPATIBILITY[HeadGeometry.CHEESE]


@pytest.mark.parametrize(
    ("head", "drive"),
    [
        ("hex", "phillips"),
        ("cheese", "internal_hex"),
        ("countersunk", "external_hex"),
        ("pan", "internal_hex"),
        ("raised_countersunk", "external_hex"),
    ],
)
def test_invalid_head_drive_combinations_are_rejected(head, drive) -> None:
    with pytest.raises(SelectionError) as caught:
        check_head_drive(HeadGeometry(head), DriveType(drive))
    assert caught.value.field == "drive"


@pytest.mark.parametrize(
    ("head", "drive"),
    [
        ("hex", "external_hex"),
        ("flanged_hex", "external_hex"),
        ("countersunk", "phillips"),
        ("button", "internal_hex"),
        ("cheese", "slotted"),
    ],
)
def test_valid_head_drive_combinations_are_accepted(head, drive) -> None:
    check_head_drive(HeadGeometry(head), DriveType(drive))


def test_headed_selection_requires_canonical_micrometres() -> None:
    selection = HeadedSelection(
        head="hex",
        drive="external_hex",
        diameter_um=8000,
        pitch_um=1250,
        length_um=30000,
        thread_coverage="partial",
    )
    assert selection.head is HeadGeometry.HEX
    assert selection.drive is DriveType.EXTERNAL_HEX
    assert selection.thread_coverage is ThreadCoverage.PARTIAL

    with pytest.raises(SelectionError):
        HeadedSelection(
            head="hex",
            drive="external_hex",
            diameter_um=8.0,  # type: ignore[arg-type]  millimetres are not canonical
            pitch_um=1250,
            length_um=30000,
            thread_coverage="full",
        )
    with pytest.raises(SelectionError):
        HeadedSelection(
            head="hex",
            drive="external_hex",
            diameter_um=True,  # type: ignore[arg-type]
            pitch_um=1250,
            length_um=30000,
            thread_coverage="full",
        )
    with pytest.raises(SelectionError):
        HeadedSelection(
            head="hex",
            drive="external_hex",
            diameter_um=8000,
            pitch_um=-1,
            length_um=30000,
            thread_coverage="full",
        )


def test_selection_rejects_incompatible_head_and_drive() -> None:
    with pytest.raises(SelectionError):
        HeadedSelection(
            head="hex",
            drive="phillips",
            diameter_um=8000,
            pitch_um=1250,
            length_um=30000,
            thread_coverage="full",
        )


def test_set_screw_selection_has_no_head_and_restricted_drives() -> None:
    selection = SetScrewSelection(
        point="dog",
        drive="slotted",
        diameter_um=5000,
        pitch_um=800,
        length_um=10000,
    )
    assert selection.point is PointGeometry.DOG
    assert not hasattr(selection, "head")
    assert DriveType.EXTERNAL_HEX not in SET_SCREW_DRIVES
    with pytest.raises(SelectionError):
        SetScrewSelection(
            point="flat",
            drive="external_hex",
            diameter_um=5000,
            pitch_um=800,
            length_um=10000,
        )


def test_nut_and_washer_selections() -> None:
    nut = NutSelection(geometry="flanged", diameter_um=8000, pitch_um=1250)
    assert nut.geometry is NutGeometry.FLANGED
    assert not hasattr(nut, "head")

    washer = WasherSelection(geometry="flat", diameter_um=8000, form="A")
    assert washer.geometry is WasherGeometry.FLAT
    assert not hasattr(washer, "pitch_um")
    with pytest.raises(SelectionError):
        WasherSelection(geometry="flat", diameter_um=8000, form="not valid!")


def test_standard_preference_accepted_as_mapping_or_object() -> None:
    preference = StandardPreference(system="synth", number="9002")
    assert preference.system == "SYNTH"
    selection = NutSelection(
        geometry="hex",
        diameter_um=8000,
        pitch_um=1250,
        standard_preference={"system": "SYNTH", "number": "9002"},
    )
    assert selection.standard_preference is not None
    assert selection.standard_preference.key == preference.key


def test_selection_mapping_is_json_safe() -> None:
    selection = HeadedSelection(
        head="hex",
        drive="external_hex",
        diameter_um=8000,
        pitch_um=1250,
        length_um=30000,
        thread_coverage="partial",
        standard_preference=StandardPreference("SYNTH", "9002"),
    )
    mapping = selection_to_mapping(selection)
    assert mapping == {
        "category": "headed_fastener",
        "diameter_um": 8000,
        "head": "hex",
        "drive": "external_hex",
        "pitch_um": 1250,
        "length_um": 30000,
        "thread_coverage": "partial",
        "standard_preference": {"system": "SYNTH", "number": "9002"},
    }


def test_length_reference_values_are_explicit() -> None:
    assert {member.value for member in LengthReference} == {
        "from_bearing_face",
        "including_head",
        "overall",
        "standard_defined",
    }
