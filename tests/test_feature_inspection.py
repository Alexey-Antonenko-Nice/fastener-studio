"""Executable pre-generation and post-STEP feature-inspection regressions."""

from __future__ import annotations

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


def test_simplified_partial_socket_transition_is_unobservable(catalogue, tmp_path: Path):
    pitch = parse_length_um("1")
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um("6"),
            pitch_um=pitch,
            length_um=parse_length_um("30"),
            thread_coverage=ThreadCoverage.PARTIAL,
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )
    resolved = replace(resolved, selection={**resolved.selection, "thread_start_mm": 8.5})
    geometry = build_socket_head_fastener(resolved)
    step = export_step(geometry.solid, tmp_path / "m6x35-simplified.step")
    rows = inspect_reimported_step(resolved, geometry.solid, "simplified", step)
    transition = next(row for row in rows if row.feature_id == "socket.thread_transition")
    assert transition.status == "unobservable"
    assert transition.expected_value_mm == 8.5


def test_variant_coverage_is_exact_and_registered(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    report = validate_variant_coverage(project_root)
    assert report == {
        "row_count": 57,
        "unique_variant_count": 57,
        "duplicate_variant_ids": [],
        "missing_modules": [],
        "ok": True,
    }
