"""Executable pre-generation and post-STEP feature-inspection regressions."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadedSelection,
    HeadGeometry,
    NutSelection,
    ThreadCoverage,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import export_step
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.domain.resolved import ResolvedDimension
from fastener_studio.inspection.checklists import validate_variant_coverage
from fastener_studio.inspection.post_export import inspect_reimported_step
from fastener_studio.inspection.pre_generation import (
    FeatureRequirementError,
    inspect_resolved_requirements,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


@pytest.fixture(scope="module")
def m64_catalogue():
    return load_catalogue(Path(__file__).parent / "fixtures" / "inspection-m64")


@pytest.fixture(scope="module")
def partial_socket_catalogue():
    return load_catalogue(Path(__file__).parent / "fixtures" / "inspection-iso4762")


@pytest.fixture(scope="module")
def approved_socket_catalogue():
    return load_catalogue(
        Path(__file__).parent / "fixtures" / "inspection-approved-iso4762"
    )


@pytest.fixture(scope="module")
def approved_m16_catalogue():
    return load_catalogue(
        Path(__file__).parent / "fixtures" / "inspection-approved-iso4032"
    )


@pytest.fixture(scope="module")
def production_catalogue():
    return load_catalogue(Path(__file__).resolve().parents[1] / "data" / "datasets")


def socket(catalogue, diameter="6", length="20", representation=ThreadRepresentation.SIMPLIFIED):
    pitch = "1" if diameter == "6" else "1.25"
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um(pitch),
            length_um=parse_length_um(length),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )
    geometry = build_socket_head_fastener(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def nut(catalogue, diameter="6", representation=ThreadRepresentation.SIMPLIFIED):
    pitch = "1" if diameter == "6" else "0.35"
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um(pitch),
            standard_preference=StandardPreference("SYNTH", "9076"),
        ),
    )
    geometry = build_hex_nut(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def m64_nut(catalogue, representation, *, legacy=False):
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("64"),
            pitch_um=parse_length_um("6"),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="not-stated", dataset_id="inspection-m64-iso4032"
            ),
        ),
    )
    if legacy:
        dimensions = dict(resolved.dimensions)
        for key, value in (
            ("nut_top_chamfer_radial", 1_200),
            ("nut_top_chamfer_axial", 800),
            ("nut_bottom_chamfer_radial", 1_200),
            ("nut_bottom_chamfer_axial", 800),
        ):
            dimensions[key] = ResolvedDimension(key, "length", value, None, "cad", None)
        resolved = replace(resolved, dimensions=dimensions)
    geometry = build_hex_nut(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def partial_socket(catalogue, length, representation):
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um("6"),
            pitch_um=parse_length_um("1"),
            length_um=parse_length_um(str(length)),
            thread_coverage=ThreadCoverage.PARTIAL,
            standard_preference=StandardPreference(
                "ISO", "4762", edition="2004",
                dataset_id="inspection-iso4762-partial",
            ),
        ),
    )
    geometry = build_socket_head_fastener(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def approved_socket(catalogue, diameter, length, representation):
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um("1" if diameter == "6" else "1.25"),
            length_um=parse_length_um(length),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference(
                "ISO", "4762", edition="2004",
                dataset_id="inspection-iso4762-approved",
            ),
        ),
    )
    geometry = build_socket_head_fastener(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def approved_m16_nut(catalogue, representation):
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("1.6"),
            pitch_um=parse_length_um("0.35"),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="not-stated",
                dataset_id="inspection-m1.6-iso4032",
            ),
        ),
    )
    geometry = build_hex_nut(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def production_nut(catalogue, diameter, representation):
    pitch = {"6": "1", "8": "1.25", "10": "1.5"}[diameter]
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um(pitch),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="2023",
                dataset_id="iso-4032-2023-hex",
            ),
        ),
    )
    geometry = build_hex_nut(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


@pytest.mark.parametrize("representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_accepted_socket_and_nut_references_pass(catalogue, tmp_path: Path, representation):
    for resolved, geometry in (socket(catalogue, representation=representation),
                               nut(catalogue, representation=representation)):
        inspect_resolved_requirements(resolved)
        step = export_step(geometry.solid, tmp_path / f"{resolved.category.value}-{representation.value}.step")
        rows = inspect_reimported_step(resolved, geometry.solid, representation.value, step)
        failures = [row for row in rows if row.status == "fail"]
        if resolved.category.value == "headed_fastener":
            assert not failures, [(row.feature_id, row.actual_measurement, row.reason) for row in failures]
        else:
            assert not failures, [(row.feature_id, row.actual_measurement, row.reason) for row in failures]


@pytest.mark.parametrize(
    "representation",
    [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL],
)
def test_approved_socket_sizes_pass_all_four_chamfer_ids(
    approved_socket_catalogue,
    tmp_path: Path,
    representation,
):
    cases = (
        # diameter, length, tip diameter, upper radial, lower radial,
        # socket-entrance opening
        ("6", "20", 6 - 0.8 * math.tan(math.radians(40)), 0.5, 0.3, 6.2),
        ("8", "30", 8 - 1.0, 0.6, 0.4, 7.5),
    )
    for diameter, length, tip, upper, lower, entrance in cases:
        resolved, geometry = approved_socket(
            approved_socket_catalogue, diameter, length, representation
        )
        inspect_resolved_requirements(resolved)
        step = export_step(
            geometry.solid,
            tmp_path / f"approved-socket-M{diameter}-{representation.value}.step",
        )
        rows = inspect_reimported_step(
            resolved, geometry.solid, representation.value, step
        )
        assert not [row for row in rows if row.status == "fail"], [
            (row.feature_id, row.actual_measurement, row.reason)
            for row in rows if row.status == "fail"
        ]
        by_id = {row.feature_id: row for row in rows}
        for feature_id, expected in (
            ("socket.thread_tip", tip),
            ("socket.head_top", upper),
            ("socket.head_lower", lower),
            ("socket.entrance", entrance),
        ):
            row = by_id[feature_id]
            assert row.status == "pass"
            assert row.expected_value_mm == pytest.approx(expected, abs=1e-6)
            assert row.actual_measurement == pytest.approx(expected, abs=0.02)


@pytest.mark.parametrize(
    "representation",
    [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL],
)
def test_earlier_missing_socket_chamfers_fail_expected_features(
    approved_socket_catalogue,
    tmp_path: Path,
    representation,
):
    chamfer_keys = (
        "end_chamfer_length",
        "end_chamfer_angle_deg",
        "head_top_chamfer_radial",
        "head_top_chamfer_axial",
        "head_lower_chamfer_radial",
        "head_lower_chamfer_axial",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
    )
    for diameter, length in (("6", "20"), ("8", "30")):
        reference, _ = approved_socket(
            approved_socket_catalogue, diameter, length, representation
        )
        dimensions = {
            key: value for key, value in reference.dimensions.items()
            if key not in chamfer_keys
        }
        defective = replace(reference, dimensions=dimensions)
        geometry = build_socket_head_fastener(
            defective,
            GeometryOptions(thread_representation=representation),
        )
        step = export_step(
            geometry.solid,
            tmp_path / f"earlier-socket-M{diameter}-{representation.value}.step",
        )
        rows = inspect_reimported_step(
            reference, geometry.solid, representation.value, step
        )
        by_id = {row.feature_id: row for row in rows}
        assert by_id["body.solid"].status == "pass"
        assert by_id["socket.head_diameter"].status == "pass"
        assert by_id["socket.head_height"].status == "pass"
        for feature_id in (
            "socket.thread_tip",
            "socket.head_top",
            "socket.head_lower",
            "socket.entrance",
        ):
            assert by_id[feature_id].status == "fail", (
                feature_id,
                by_id[feature_id].actual_measurement,
                by_id[feature_id].reason,
            )


@pytest.mark.parametrize(
    "representation",
    [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL],
)
def test_approved_nut_sizes_pass_outer_and_bore_entrance_ids(
    approved_m16_catalogue,
    m64_catalogue,
    production_catalogue,
    tmp_path: Path,
    representation,
):
    cases = (
        # key, catalogue, outer radial/axial, bore opening/depth
        ("m1.6", approved_m16_catalogue, 0.2, 0.3, 2.0, 0.3),
        ("m6", production_catalogue, 0.7, 0.3, 6.4, 0.3),
        ("m8", production_catalogue, 0.8, 0.4, 8.4, 0.4),
        ("m10", production_catalogue, 0.8, 0.4, 10.4, 0.4),
        ("m64", m64_catalogue, 6.6, 2.73, 64.4, 0.8),
    )
    for key, catalogue, radial, axial, opening, depth in cases:
        if key == "m1.6":
            resolved, geometry = approved_m16_nut(catalogue, representation)
        elif key == "m64":
            resolved, geometry = m64_nut(catalogue, representation)
        else:
            resolved, geometry = production_nut(
                catalogue, key.removeprefix("m"), representation
            )
        inspect_resolved_requirements(resolved)
        step = export_step(
            geometry.solid,
            tmp_path / f"approved-{key}-{representation.value}.step",
        )
        rows = inspect_reimported_step(
            resolved, geometry.solid, representation.value, step
        )
        assert not [row for row in rows if row.status == "fail"], [
            (row.feature_id, row.actual_measurement, row.reason)
            for row in rows if row.status == "fail"
        ]
        by_id = {row.feature_id: row for row in rows}
        for feature_id, expected in (
            ("nut.external_top", radial),
            ("nut.external_top_depth", axial),
            ("nut.external_bottom", radial),
            ("nut.external_bottom_depth", axial),
            ("nut.bore_upper", opening),
            ("nut.bore_upper_depth", depth),
            ("nut.bore_lower", opening),
            ("nut.bore_lower_depth", depth),
        ):
            row = by_id[feature_id]
            assert row.status == "pass"
            assert row.expected_value_mm == pytest.approx(expected, abs=1e-6)
            assert row.actual_measurement == pytest.approx(expected, abs=0.02)


def test_missing_socket_chamfer_is_pre_generation_failure(catalogue):
    resolved, _ = socket(catalogue)
    dimensions = dict(resolved.dimensions)
    dimensions.pop("head_top_chamfer_radial")
    damaged = replace(resolved, dimensions=dimensions)
    with pytest.raises(FeatureRequirementError) as caught:
        inspect_resolved_requirements(damaged)
    assert "socket.head_top" in str(caught.value)
    assert "head_top_chamfer_radial" in str(caught.value)


def test_missing_nut_external_chamfer_is_pre_generation_failure(catalogue):
    resolved, _ = nut(catalogue)
    dimensions = dict(resolved.dimensions)
    dimensions.pop("nut_top_chamfer_radial")
    damaged = replace(resolved, dimensions=dimensions)
    with pytest.raises(FeatureRequirementError) as caught:
        inspect_resolved_requirements(damaged)
    assert "nut.external_top" in str(caught.value)
    assert "nut_top_chamfer_radial" in str(caught.value)


@pytest.mark.parametrize("representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_sharp_socket_top_chamfer_is_post_export_failure(catalogue, tmp_path: Path, representation):
    resolved, geometry = socket(catalogue, representation=representation)
    dimensions = dict(resolved.dimensions)
    dimensions.pop("head_top_chamfer_radial")
    dimensions.pop("head_top_chamfer_axial")
    damaged = replace(resolved, dimensions=dimensions)
    sharp = build_socket_head_fastener(damaged)
    step = export_step(sharp.solid, tmp_path / f"sharp-{representation.value}.step")
    rows = inspect_reimported_step(damaged, sharp.solid, representation.value, step)
    top = next(row for row in rows if row.feature_id == "socket.head_top")
    assert top.status == "fail"
    assert "required input missing" in top.reason


def test_lower_and_upper_socket_locations_are_independent(catalogue, tmp_path: Path):
    resolved, geometry = socket(catalogue)
    dimensions = dict(resolved.dimensions)
    dimensions.pop("head_lower_chamfer_radial")
    dimensions.pop("head_lower_chamfer_axial")
    damaged = replace(resolved, dimensions=dimensions)
    missing_lower = build_socket_head_fastener(damaged)
    step = export_step(missing_lower.solid, tmp_path / "missing-lower.step")
    rows = inspect_reimported_step(damaged, missing_lower.solid, "simplified", step)
    ids = {row.feature_id: row.status for row in rows}
    assert ids["socket.head_lower"] == "fail"
    assert ids["socket.head_top"] == "pass"


@pytest.mark.parametrize("representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_approved_m64_chamfers_pass_independently_after_step_reimport(
    m64_catalogue, tmp_path: Path, representation
):
    resolved, geometry = m64_nut(m64_catalogue, representation)
    inspect_resolved_requirements(resolved)
    step = export_step(geometry.solid, tmp_path / f"m64-approved-{representation.value}.step")
    rows = inspect_reimported_step(resolved, geometry.solid, representation.value, step)
    by_id = {row.feature_id: row for row in rows}

    assert by_id["body.solid"].status == "pass"
    assert by_id["nut.width_across_flats"].status == "pass"
    assert by_id["nut.height"].status == "pass"
    for feature_id, expected in (
        ("nut.external_top", 6.60),
        ("nut.external_top_depth", 2.73),
        ("nut.external_bottom", 6.60),
        ("nut.external_bottom_depth", 2.73),
    ):
        assert by_id[feature_id].expected_value_mm == expected
        assert by_id[feature_id].actual_measurement == pytest.approx(expected, abs=0.02)
        assert by_id[feature_id].status == "pass"
    assert by_id["nut.general_external_chamfer_proportion"].status == "open"


@pytest.mark.parametrize("representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_legacy_m64_chamfers_fail_each_approved_location_on_valid_step(
    m64_catalogue, tmp_path: Path, representation
):
    resolved, geometry = m64_nut(m64_catalogue, representation, legacy=True)
    assert geometry.solid.isValid()
    step = export_step(geometry.solid, tmp_path / f"m64-legacy-{representation.value}.step")
    rows = inspect_reimported_step(resolved, geometry.solid, representation.value, step)
    by_id = {row.feature_id: row for row in rows}

    assert by_id["body.solid"].status == "pass"
    assert by_id["nut.width_across_flats"].status == "pass"
    assert by_id["nut.height"].status == "pass"
    for feature_id, expected, actual in (
        ("nut.external_top", 6.60, 1.20),
        ("nut.external_top_depth", 2.73, 0.80),
        ("nut.external_bottom", 6.60, 1.20),
        ("nut.external_bottom_depth", 2.73, 0.80),
    ):
        assert by_id[feature_id].expected_value_mm == expected
        assert by_id[feature_id].actual_measurement == pytest.approx(actual, abs=0.02)
        assert by_id[feature_id].status == "fail"


@pytest.mark.parametrize(
    ("length", "expected_start"),
    [(35, 8.5), (40, 13.5), (60, 33.5)],
)
@pytest.mark.parametrize(
    "representation",
    [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL],
)
def test_iso4762_partial_thread_controls_use_resolved_start_and_step_landmarks(
    partial_socket_catalogue,
    tmp_path: Path,
    length: int,
    expected_start: float,
    representation: ThreadRepresentation,
):
    resolved, geometry = partial_socket(
        partial_socket_catalogue, length, representation
    )
    assert resolved.thread is not None
    assert resolved.length is not None
    assert resolved.thread.threaded_length_um == parse_length_um("26.5")
    assert resolved.length.nominal_um / 1000.0 - (
        resolved.thread.threaded_length_um / 1000.0
    ) == pytest.approx(expected_start)
    assert geometry.metadata["unthreaded_diameter_mm"] == pytest.approx(6.0)
    assert geometry.metadata["nominal_major_diameter_mm"] == pytest.approx(6.0)

    step = export_step(
        geometry.solid,
        tmp_path / f"iso4762-m6x{length}-{representation.value}.step",
    )
    rows = inspect_reimported_step(
        resolved, geometry.solid, representation.value, step
    )
    by_id = {row.feature_id: row for row in rows}

    if representation is ThreadRepresentation.SIMPLIFIED:
        transition_input = by_id["socket.thread_transition_input"]
        extent_input = by_id["socket.threaded_extent_input"]
        transition = by_id["socket.thread_transition"]
        extent = by_id["socket.threaded_extent"]
        assert transition_input.expected_value_mm == expected_start
        assert transition_input.actual_measurement == expected_start
        assert transition_input.status == "pass"
        assert extent_input.expected_value_mm == 26.5
        assert extent_input.actual_measurement == 26.5
        assert extent_input.status == "pass"
        assert transition.expected_value_mm == expected_start
        assert transition.actual_measurement is None
        assert transition.status == "unobservable"
        assert extent.expected_value_mm == 26.5
        assert extent.actual_measurement is None
        assert extent.status == "unobservable"
        assert "equal diameters" in transition.reason
    else:
        transition_input = by_id["socket.thread_transition_input"]
        extent_input = by_id["socket.threaded_extent_input"]
        groove = by_id["socket.thread_transition_visual_groove"]
        transition = by_id["socket.thread_transition"]
        extent = by_id["socket.threaded_extent"]
        assert transition_input.expected_value_mm == expected_start
        assert transition_input.actual_measurement == expected_start
        assert transition_input.status == "pass"
        assert extent_input.expected_value_mm == 26.5
        assert extent_input.actual_measurement == 26.5
        assert extent_input.status == "pass"
        assert groove.location.startswith("bearing-adjacent visual groove root centre")
        assert groove.expected_value_mm == pytest.approx(expected_start + 1.1375)
        assert groove.actual_measurement == pytest.approx(expected_start + 1.1375, abs=0.02)
        assert groove.status == "pass"
        assert transition.expected_value_mm == expected_start
        assert transition.actual_measurement == pytest.approx(expected_start, abs=0.02)
        assert transition.status == "pass"
        assert extent.expected_value_mm == 26.5
        assert extent.actual_measurement == pytest.approx(26.5, abs=0.02)
        assert extent.status == "pass"


def test_variant_coverage_is_exact_and_registered(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    report = validate_variant_coverage(project_root)
    assert report["inventory_row_count"] == 57
    assert report["checklist_registry_count"] == 57
    assert report["coverage_row_count"] == 57
    assert report["missing_variant_ids"] == []
    assert report["extra_variant_ids"] == []
    assert report["missing_coverage_ids"] == []
    assert report["extra_coverage_ids"] == []
    assert report["duplicate_inventory_ids"] == []
    assert report["duplicate_checklist_ids"] == []
    assert report["duplicate_coverage_ids"] == []
    assert report["documented_variant_count"] == 57
    assert report["executable_step_inspection_count"] == 2
    assert report["executable_step_inspection_variants"] == [
        "head:cylindrical:internal_hex",
        "nut:hex",
    ]
    assert report["missing_modules"] == []
    assert report["ok"] is True
