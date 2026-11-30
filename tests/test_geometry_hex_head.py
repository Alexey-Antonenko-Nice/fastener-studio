"""Independent hexagonal generator: geometry, limits and STEP round-trip."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    NutGeometry,
    NutSelection,
    ThreadCoverage,
)
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import (
    InconsistentGeometryDimension,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from fastener_studio.geometry.hex_head import (
    build_hex_head_fastener,
    _ideal_corner_diameter,
)
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import (
    slice_extents,
    validate_hex_head_geometry,
    validate_step_round_trip,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad

MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def resolved_hex(
    catalogue,
    diameter: str = "6.0",
    pitch: str = "1.0",
    length: str = "30",
    coverage: str = "partial",
):
    selection = HeadedSelection(
        head=HeadGeometry.HEX,
        drive=DriveType.EXTERNAL_HEX,
        diameter_um=MM(diameter),
        pitch_um=MM(pitch),
        length_um=MM(length),
        thread_coverage=ThreadCoverage(coverage),
        standard_preference=StandardPreference("SYNTH", "9060"),
    )
    return resolve(catalogue, selection)


def with_dimension(resolved, key: str, value_um: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_um=value_um)
    return replace(resolved, dimensions=dimensions)


def with_angle(resolved, key: str, value_mdeg: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_mdeg=value_mdeg)
    return replace(resolved, dimensions=dimensions)


def without_dimension(resolved, key: str):
    dimensions = dict(resolved.dimensions)
    dimensions.pop(key)
    return replace(resolved, dimensions=dimensions)


# --------------------------------------------------------------------------- #
# Construction and coordinate contract
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("diameter", "pitch", "length", "coverage"),
    [
        ("4.0", "0.7", "12", "full"),
        ("4.0", "0.7", "16", "partial"),
        ("4.0", "0.7", "20", "partial"),
        ("5.0", "0.8", "16", "full"),
        ("5.0", "0.8", "20", "partial"),
        ("5.0", "0.8", "25", "full"),
        ("6.0", "1.0", "20", "full"),
        ("6.0", "1.0", "30", "partial"),
        ("6.0", "1.0", "40", "full"),
        ("6.0", "1.0", "40", "partial"),
        ("10.0", "1.5", "30", "full"),
        ("10.0", "1.5", "50", "partial"),
        ("10.0", "1.5", "60", "full"),
    ],
)
def test_generated_geometry_meets_contract(
    catalogue, diameter, pitch, length, coverage
) -> None:
    resolved = resolved_hex(catalogue, diameter, pitch, length, coverage)
    geometry = build_hex_head_fastener(resolved)
    report = validate_hex_head_geometry(geometry, resolved)
    assert report["ok"], report["problems"]

    metadata = geometry.metadata
    assert metadata["thread_representation"] == "simplified"
    assert metadata["thread_envelope"] == "nominal_major_diameter"
    assert metadata["thread_coverage"] == coverage
    assert metadata["production_supported"] is False

    box = geometry.solid.BoundingBox()
    assert box.zmin == pytest.approx(-metadata["length_mm"], abs=1e-6)
    assert box.zmax == pytest.approx(metadata["head_height_mm"], abs=1e-6)
    assert box.xlen == pytest.approx(metadata["width_across_flats_mm"], abs=1e-6)
    assert box.ylen == pytest.approx(metadata["ideal_corner_diameter_mm"], abs=1e-6)
    assert len(geometry.solid.Solids()) == 1


def test_orientation_puts_two_flats_parallel_to_the_yz_plane(catalogue) -> None:
    resolved = resolved_hex(catalogue, "10.0", "1.5", "30", "full")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    across_flats = metadata["width_across_flats_mm"]
    corner = _ideal_corner_diameter(across_flats)

    sample = slice_extents(geometry.solid, metadata["head_height_mm"] * 0.6)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(across_flats, abs=5e-3)
    assert sample["ylen"] == pytest.approx(corner, abs=5e-3)
    assert metadata["hex_orientation_deg"] == 30.0


def test_bearing_plane_origin_and_head_body_extents(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    box = geometry.solid.BoundingBox()
    assert box.zmin == pytest.approx(-30.0, abs=1e-6)
    assert box.zmax == pytest.approx(4.0, abs=1e-6)
    assert (box.xmin + box.xmax) / 2 == pytest.approx(0.0, abs=1e-6)
    assert (box.ymin + box.ymax) / 2 == pytest.approx(0.0, abs=1e-6)
    assert metadata["coordinate_system"]["origin"] == "centre_of_bearing_face"
    assert metadata["coordinate_system"]["head_direction"] == "+Z"


# --------------------------------------------------------------------------- #
# Thread coverage
# --------------------------------------------------------------------------- #


def test_full_and_partial_envelopes_can_be_identical_but_semantically_different(
    catalogue,
) -> None:
    full = build_hex_head_fastener(
        resolved_hex(catalogue, "6.0", "1.0", "30", "full")
    )
    partial = build_hex_head_fastener(
        resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    )
    assert full.metadata["thread_coverage"] == "full"
    assert partial.metadata["thread_coverage"] == "partial"
    assert full.metadata["threaded_length_mm"] == pytest.approx(30.0)
    assert partial.metadata["threaded_length_mm"] == pytest.approx(15.0)
    assert partial.metadata["unthreaded_length_mm"] == pytest.approx(15.0)
    # The unthreaded shank is nominally the same diameter, so the simplified
    # solids are identical even though the coverage meaning is not.
    assert full.solid.Volume() == pytest.approx(partial.solid.Volume(), rel=1e-9)


@pytest.mark.parametrize(
    ("shank_um", "expected_mm"),
    [(5_500, 5.5), (6_000, 6.0), (7_000, 7.0)],
)
def test_partial_threading_supports_reduced_equal_and_enlarged_shanks(
    catalogue, shank_um, expected_mm
) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "shank_diameter", shank_um)
    geometry = build_hex_head_fastener(changed)
    assert geometry.metadata["unthreaded_diameter_mm"] == pytest.approx(expected_mm)
    assert validate_hex_head_geometry(geometry, changed)["ok"]

    sample = slice_extents(geometry.solid, -30.0 + 15.0 + 5.0)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(expected_mm, abs=5e-3)


def test_enlarged_shank_volume_is_larger_than_the_equal_shank(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    equal = build_hex_head_fastener(resolved)
    enlarged = build_hex_head_fastener(with_dimension(resolved, "shank_diameter", 7_000))
    reduced = build_hex_head_fastener(with_dimension(resolved, "shank_diameter", 5_500))
    assert reduced.solid.Volume() < equal.solid.Volume() < enlarged.solid.Volume()


def test_enlarged_shank_without_a_bearing_feature_is_supported(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "16", "partial")
    changed = with_dimension(resolved, "shank_diameter", 5_000)
    geometry = build_hex_head_fastener(changed)
    assert geometry.metadata["unthreaded_diameter_mm"] == pytest.approx(5.0)
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_enlarged_shank_larger_than_the_bearing_face_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_head_fastener(with_dimension(resolved, "shank_diameter", 9_000))


def test_enlarged_shank_without_bearing_larger_than_the_head_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "16", "partial")
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_head_fastener(with_dimension(resolved, "shank_diameter", 8_000))


def test_simplified_envelope_is_the_nominal_major_diameter(catalogue) -> None:
    resolved = resolved_hex(catalogue, "10.0", "1.5", "50", "partial")
    geometry = build_hex_head_fastener(resolved)
    sample = slice_extents(geometry.solid, -50.0 + 13.0)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(10.0, abs=5e-3)


# --------------------------------------------------------------------------- #
# Optional head features
# --------------------------------------------------------------------------- #


def test_bearing_feature_diameter_and_height(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    assert metadata["bearing_face_diameter_mm"] == pytest.approx(8.7)
    assert metadata["bearing_face_height_mm"] == pytest.approx(0.5)
    sample = slice_extents(geometry.solid, 0.25)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(8.7, abs=5e-3)


def test_head_chamfer_is_conical_and_documented(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    expected_depth = (metadata["ideal_corner_diameter_mm"] - 10.0) / 2 * math.tan(
        math.radians(25.0)
    )
    assert metadata["head_chamfer_angle_deg"] == pytest.approx(25.0)
    assert metadata["head_chamfer_angle_from_axis_deg"] == pytest.approx(65.0)
    assert metadata["head_chamfer_depth_mm"] == pytest.approx(expected_depth)
    assert metadata["head_top_face_diameter_mm"] == pytest.approx(10.0)

    top = slice_extents(geometry.solid, 4.0 - 0.01)
    assert top is not None and top["xlen"] == pytest.approx(10.0, abs=5e-3)
    mid = slice_extents(geometry.solid, 4.0 - expected_depth / 2)
    assert mid is not None
    assert 10.0 < mid["ylen"] < metadata["ideal_corner_diameter_mm"]


def test_absent_optional_features_are_not_invented(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "16", "partial")
    resolved = without_dimension(resolved, "head_chamfer_angle_deg")
    geometry = build_hex_head_fastener(resolved)
    assert geometry.metadata["bearing_face_diameter_mm"] is None
    assert geometry.metadata["head_chamfer_angle_deg"] is None
    assert geometry.metadata["head_chamfer_depth_mm"] is None
    assert geometry.metadata["end_chamfer_length_mm"] is None
    assert geometry.metadata["tip_diameter_mm"] is None
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_under_head_transition_is_measured(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    assert metadata["transition_radius_mm"] == pytest.approx(0.25)
    assert metadata["transition_outer_diameter_mm"] == pytest.approx(6.5)
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_end_chamfer_reduces_the_tip(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    assert metadata["end_chamfer_length_mm"] == pytest.approx(0.8)
    assert metadata["end_chamfer_angle_deg"] == pytest.approx(40.0)
    assert metadata["tip_diameter_mm"] == pytest.approx(
        6.0 - 2 * 0.8 * math.tan(math.radians(40.0))
    )
    tip_sample = slice_extents(geometry.solid, -30.0 + 0.1)
    assert tip_sample is not None
    assert tip_sample["xlen"] < 6.0


# --------------------------------------------------------------------------- #
# Options and refusals
# --------------------------------------------------------------------------- #


def test_default_thread_representation_is_simplified() -> None:
    assert GeometryOptions().thread_representation is ThreadRepresentation.SIMPLIFIED


def test_detailed_thread_representation_is_refused() -> None:
    with pytest.raises(UnsupportedThreadRepresentation) as caught:
        GeometryOptions(thread_representation="detailed")
    assert caught.value.code == "unsupported_thread_representation"
    assert caught.value.details["requested"] == "detailed"


def test_unknown_thread_representation_is_refused() -> None:
    with pytest.raises(UnsupportedThreadRepresentation):
        GeometryOptions(thread_representation="helical")


def test_unsupported_classification_is_refused(catalogue) -> None:
    nut = resolve(
        catalogue,
        NutSelection(
            geometry=NutGeometry.HEX,
            diameter_um=MM("8.0"),
            pitch_um=MM("1.25"),
            standard_preference=StandardPreference("SYNTH", "9030"),
        ),
    )
    with pytest.raises(UnsupportedComponentGeometry) as caught:
        build_hex_head_fastener(nut)
    assert caught.value.code == "unsupported_geometry"


def test_internal_drive_is_not_treated_as_an_external_hex(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    variant = replace(resolved.variant, drive="internal_hex")
    with pytest.raises(UnsupportedComponentGeometry):
        build_hex_head_fastener(replace(resolved, variant=variant))


def test_length_reference_other_than_bearing_face_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    length = replace(resolved.length, reference="including_head")
    with pytest.raises(UnsupportedComponentGeometry):
        build_hex_head_fastener(replace(resolved, length=length))


def test_missing_geometry_dimension_is_reported(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    with pytest.raises(MissingGeometryDimension) as caught:
        build_hex_head_fastener(without_dimension(resolved, "head_height"))
    assert caught.value.field == "head_height"


def test_partial_threading_without_shank_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    with pytest.raises(MissingGeometryDimension) as caught:
        build_hex_head_fastener(without_dimension(resolved, "shank_diameter"))
    assert caught.value.field == "shank_diameter"


def test_partial_threading_without_threaded_length_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    thread = replace(resolved.thread, threaded_length_um=None)
    with pytest.raises(MissingGeometryDimension):
        build_hex_head_fastener(replace(resolved, thread=thread))


@pytest.mark.parametrize(
    ("key", "value_um"),
    [
        ("bearing_face_diameter", 12_000),  # wider than the head
        ("bearing_face_height", 4_000),  # not below overall head height
        ("shank_diameter", 9_000),  # larger than the bearing face
        ("transition_envelope_diameter", 5_000),
    ],
)
def test_inconsistent_dimensions_are_reported(catalogue, key, value_um) -> None:
    resolved = resolved_hex(catalogue)
    with pytest.raises(InconsistentGeometryDimension) as caught:
        build_hex_head_fastener(with_dimension(resolved, key, value_um))
    assert caught.value.code == "inconsistent_geometry_dimension"
    assert caught.value.field == key


def test_head_chamfer_angle_outside_supported_range_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_head_fastener(
            with_angle(resolved, "head_chamfer_angle_deg", 2_000)
        )


def test_end_chamfer_that_removes_the_tip_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    changed = with_dimension(resolved, "end_chamfer_length", 4_000)
    changed = with_angle(changed, "end_chamfer_angle_deg", 60_000)
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_head_fastener(changed)


def test_synthetic_definitions_remain_production_ineligible(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    assert resolved.production_supported is False
    with pytest.raises(DatasetNotProductionEligible):
        resolve(
            catalogue,
            HeadedSelection(
                head=HeadGeometry.HEX,
                drive=DriveType.EXTERNAL_HEX,
                diameter_um=MM("6.0"),
                pitch_um=MM("1.0"),
                length_um=MM("30"),
                thread_coverage=ThreadCoverage.PARTIAL,
                standard_preference=StandardPreference("SYNTH", "9060"),
            ),
            require_production=True,
        )


# --------------------------------------------------------------------------- #
# STEP round-trip
# --------------------------------------------------------------------------- #


def test_step_round_trip_preserves_geometry(catalogue, tmp_path: Path) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    path = tmp_path / "hex-head-m6.step"
    report = validate_step_round_trip(geometry.solid, path)

    assert report["ok"] is True
    assert report["size_bytes"] > 1000
    assert report["candidate"]["solid_count"] == 1
    assert report["candidate"]["valid"] is True
    assert report["candidate"]["volume_mm3"] == pytest.approx(
        report["reference"]["volume_mm3"], rel=1e-6
    )
    assert report["candidate"]["size_mm"] == pytest.approx(
        report["reference"]["size_mm"], abs=1e-6
    )
    assert path.is_file()
    assert list(tmp_path.iterdir()) == [path]

def test_generator_consumes_only_the_resolved_definition(catalogue, monkeypatch) -> None:
    import fastener_studio.domain.catalogue as catalogue_module
    import fastener_studio.domain.dataset as dataset_module

    def forbidden(*args, **kwargs):
        raise AssertionError("the generator must not read datasets")

    monkeypatch.setattr(catalogue_module, "load_catalogue", forbidden)
    monkeypatch.setattr(dataset_module, "load_dataset_file", forbidden)
    monkeypatch.setattr(dataset_module, "dataset_from_mapping", forbidden)

    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    assert geometry.solid.isValid()


def test_end_chamfer_must_fit_inside_the_nominal_threaded_region(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "end_chamfer_length", 15_000)
    with pytest.raises(InconsistentGeometryDimension) as caught:
        build_hex_head_fastener(changed)
    assert caught.value.field == "end_chamfer_length"


def test_transition_radius_must_leave_room_for_the_unthreaded_shank(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    thread = replace(resolved.thread, threaded_length_um=29_900)
    with pytest.raises(InconsistentGeometryDimension) as caught:
        build_hex_head_fastener(replace(resolved, thread=thread))
    assert caught.value.field == "threaded_length"


def test_transition_radius_must_be_shorter_than_the_nominal_length(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "12", "full")
    with pytest.raises(InconsistentGeometryDimension) as caught:
        build_hex_head_fastener(with_dimension(resolved, "transition_radius", 12_000))
    assert caught.value.field == "transition_radius"


def test_bearing_and_head_chamfer_must_not_overlap(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "bearing_face_height", 3_900)
    with pytest.raises(InconsistentGeometryDimension) as caught:
        build_hex_head_fastener(changed)
    assert caught.value.field == "head_chamfer_angle_deg"


def test_short_unthreaded_shank_without_transition_is_valid(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    thread = replace(resolved.thread, threaded_length_um=29_900)
    dimensions = dict(resolved.dimensions)
    dimensions.pop("transition_radius")
    dimensions.pop("transition_envelope_diameter")
    changed = replace(resolved, thread=thread, dimensions=dimensions)
    geometry = build_hex_head_fastener(changed)
    assert geometry.metadata["unthreaded_length_mm"] == pytest.approx(0.1)
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_long_end_chamfer_that_still_fits_the_threaded_region_is_valid(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "end_chamfer_length", 14_900)
    changed = with_angle(changed, "end_chamfer_angle_deg", 5_000)
    geometry = build_hex_head_fastener(changed)
    assert geometry.metadata["tip_diameter_mm"] > 0
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_thread_metadata_distinguishes_nominal_region_from_formed_thread(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    metadata = geometry.metadata
    assert metadata["threaded_length_mm"] == pytest.approx(15.0)
    assert metadata["threaded_region_length_mm"] == pytest.approx(15.0)
    assert metadata["fully_formed_thread_length_mm"] is None
    assert metadata["incomplete_thread_length_mm"] is None
    assert metadata["thread_runout_mm"] is None


def test_thread_runout_is_carried_through_when_the_dataset_declares_it(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    # SYNTH 9001 declares a 2.0 mm thread runout on this length; use it instead
    # of the 9060 dataset.
    from fastener_studio.domain.standards import StandardPreference

    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6.0"),
            pitch_um=MM("1.0"),
            length_um=MM("30"),
            thread_coverage=ThreadCoverage.PARTIAL,
            standard_preference=StandardPreference("SYNTH", "9001"),
        ),
    )
    geometry = build_hex_head_fastener(resolved)
    assert geometry.metadata["thread_runout_mm"] == pytest.approx(2.0)


def test_geometry_error_taxonomy_matches_the_documentation() -> None:
    from fastener_studio.geometry import errors

    concrete = [
        value
        for value in vars(errors).values()
        if isinstance(value, type)
        and issubclass(value, errors.GeometryError)
        and value is not errors.GeometryError
    ]
    assert len(concrete) == 9
    assert {value.code for value in concrete} == {
        "unsupported_geometry",
        "unsupported_thread_representation",
        "missing_geometry_dimension",
        "inconsistent_geometry_dimension",
        "visual_thread_region_too_short",
        "visual_thread_complexity_exceeded",
        "cad_kernel_failure",
        "invalid_geometry",
        "step_validation_failure",
    }


def test_ideal_corner_diameter_is_not_a_standard_corner_limit(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved)
    assert geometry.metadata["ideal_corner_diameter_mm"] == pytest.approx(20 / math.sqrt(3))
    assert geometry.metadata["standard_minimum_corner_limit_mm"] is None
    assert geometry.metadata["standard_corner_limit_status"] == "deferred_schema_not_supported"
