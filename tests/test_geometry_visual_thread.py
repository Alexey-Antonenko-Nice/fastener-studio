"""Visual non-helical thread representation: profile, placement and validation."""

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
    ThreadCoverage,
)
from fastener_studio.domain.errors import DatasetNotProductionEligible
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import import_step
from fastener_studio.geometry.hex_head import HexHeadGeometry, build_hex_head_fastener
from fastener_studio.geometry.errors import (
    InconsistentGeometryDimension,
    VisualThreadComplexityExceeded,
    VisualThreadRegionTooShort,
)
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import (
    cylindrical_bands,
    slice_extents,
    validate_hex_head_geometry,
    validate_step_round_trip,
)
from fastener_studio.geometry.visual_thread import (
    MAX_VISUAL_GROOVES,
    append_visual_profile_points,
    plan_visual_grooves,
    visual_thread_parameters,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad

MM = parse_length_um
VISUAL = GeometryOptions(thread_representation=ThreadRepresentation.VISUAL)
SIMPLIFIED = GeometryOptions()
EXPECTED_VISUAL_DEPTH_RATIO = 5.0 * math.sqrt(3.0) / 16.0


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
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM(diameter),
            pitch_um=MM(pitch),
            length_um=MM(length),
            thread_coverage=ThreadCoverage(coverage),
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )


def with_dimension(resolved, key: str, value_um: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_um=value_um)
    return replace(resolved, dimensions=dimensions)


def with_angle(resolved, key: str, value_mdeg: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_mdeg=value_mdeg)
    return replace(resolved, dimensions=dimensions)


def with_thread_length(resolved, value_um: int):
    return replace(resolved, thread=replace(resolved.thread, threaded_length_um=value_um))


def with_length(resolved, value_um: int):
    return replace(resolved, length=replace(resolved.length, nominal_um=value_um))


# --------------------------------------------------------------------------- #
# Selection and defaults
# --------------------------------------------------------------------------- #


def test_simplified_remains_the_default_and_visual_is_selectable() -> None:
    assert GeometryOptions().thread_representation is ThreadRepresentation.SIMPLIFIED
    assert VISUAL.thread_representation is ThreadRepresentation.VISUAL


def test_visual_generates_one_valid_solid(catalogue) -> None:
    resolved = resolved_hex(catalogue)
    geometry = build_hex_head_fastener(resolved, VISUAL)
    assert geometry.solid.isValid()
    assert len(geometry.solid.Solids()) == 1
    assert geometry.solid.Volume() > 0
    assert geometry.metadata["thread_representation"] == "visual"
    assert geometry.metadata["actual_thread_representation"] == "visual"
    assert geometry.metadata["non_helical"] is True
    assert geometry.metadata["functional_thread"] is False


# --------------------------------------------------------------------------- #
# Profile mathematics
# --------------------------------------------------------------------------- #


def test_visual_profile_parameters_follow_the_pitch() -> None:
    parameters = visual_thread_parameters(6.0, 1.0)
    assert parameters.depth_mm == pytest.approx(EXPECTED_VISUAL_DEPTH_RATIO)
    assert parameters.root_diameter_mm == pytest.approx(6.0 - 2 * EXPECTED_VISUAL_DEPTH_RATIO)
    assert parameters.crest_width_mm == pytest.approx(0.125)
    assert parameters.root_width_mm == pytest.approx(0.25)
    assert parameters.flank_axial_mm == pytest.approx(0.3125)
    assert parameters.included_flank_angle_deg == 60.0

    finer = visual_thread_parameters(6.0, 0.75)
    assert finer.depth_mm == pytest.approx(parameters.depth_mm * 0.75)
    assert finer.root_diameter_mm > parameters.root_diameter_mm


def test_non_positive_visual_root_is_rejected() -> None:
    with pytest.raises(InconsistentGeometryDimension):
        visual_thread_parameters(1.0, 1.0)


def test_visual_metadata_and_groove_count(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["visual_groove_count"] == 14
    assert metadata["visual_groove_pitch_mm"] == pytest.approx(1.0)
    assert metadata["visual_crest_diameter_mm"] == pytest.approx(6.0)
    assert metadata["visual_region_length_mm"] == pytest.approx(14.2)
    assert metadata["visual_max_grooves"] == MAX_VISUAL_GROOVES
    assert metadata["visual_groove_depth_mm"] == pytest.approx(EXPECTED_VISUAL_DEPTH_RATIO)
    assert metadata["visual_root_diameter_mm"] == pytest.approx(
        6.0 - 2 * EXPECTED_VISUAL_DEPTH_RATIO
    )
    assert metadata["visual_region_start_mm"] == pytest.approx(-29.2)
    assert metadata["visual_region_end_mm"] == pytest.approx(-15.0)
    assert metadata["visual_first_groove_center_mm"] == pytest.approx(-28.6375)
    assert metadata["visual_last_groove_center_mm"] == pytest.approx(-15.6375)
    assert metadata["visual_tail_length_mm"] == pytest.approx(0.2)
    assert metadata["fully_formed_thread_length_mm"] is None
    assert metadata["incomplete_thread_length_mm"] is None
    assert metadata["threaded_region_length_mm"] == pytest.approx(15.0)


def test_visual_grooves_are_actual_brep_cylinders(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    root_radius = geometry.metadata["visual_root_diameter_mm"] / 2.0
    roots = sorted(
        (
            band
            for band in cylindrical_bands(geometry.solid)
            if abs(band["radius_mm"] - root_radius) <= 1e-6
        ),
        key=lambda band: band["z_center_mm"],
    )
    assert len(roots) == 14
    centers = [band["z_center_mm"] for band in roots]
    spacings = [b - a for a, b in zip(centers, centers[1:])]
    assert all(spacing == pytest.approx(1.0, abs=1e-6) for spacing in spacings)


def test_visual_crest_and_root_diameters_are_measured(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    crest = slice_extents(geometry.solid, metadata["visual_first_groove_center_mm"] - 0.5)
    root = slice_extents(geometry.solid, metadata["visual_first_groove_center_mm"])
    assert crest is not None and root is not None
    assert crest["xlen"] == pytest.approx(6.0, abs=5e-3)
    assert root["xlen"] == pytest.approx(metadata["visual_root_diameter_mm"], abs=5e-3)


# --------------------------------------------------------------------------- #
# Configurations and coverage
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("diameter", "pitch", "length", "coverage"),
    [
        ("4.0", "0.7", "12", "full"),
        ("5.0", "0.8", "16", "full"),
        ("6.0", "1.0", "30", "partial"),
        ("6.0", "1.0", "40", "partial"),
        ("10.0", "1.5", "60", "full"),
        ("10.0", "1.5", "60", "partial"),
    ],
)
def test_visual_representative_configurations(
    catalogue, diameter, pitch, length, coverage
) -> None:
    resolved = resolved_hex(catalogue, diameter, pitch, length, coverage)
    visual = build_hex_head_fastener(resolved, VISUAL)
    simplified = build_hex_head_fastener(resolved, SIMPLIFIED)
    report = validate_hex_head_geometry(visual, resolved)
    assert report["ok"], report["problems"]
    assert visual.metadata["visual_groove_count"] >= 1
    assert visual.solid.Volume() < simplified.solid.Volume()
    assert visual.solid.BoundingBox().zmin == pytest.approx(-float(length), abs=1e-6)
    assert visual.solid.BoundingBox().zmax == pytest.approx(
        visual.metadata["head_height_mm"], abs=1e-6
    )


def test_visual_grooves_stay_inside_the_nominal_threaded_region(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["visual_last_groove_center_mm"] < -15.0
    assert metadata["visual_region_end_mm"] == pytest.approx(-15.0)
    assert metadata["visual_region_start_mm"] > -30.0


def test_visual_does_not_cut_the_under_head_transition(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "20", "full")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["visual_region_end_mm"] == pytest.approx(-0.25)
    assert metadata["visual_last_groove_center_mm"] < -0.25
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


@pytest.mark.parametrize("shank_um", [5_500, 6_000, 7_000])
def test_visual_preserves_reduced_equal_and_enlarged_shanks(catalogue, shank_um) -> None:
    resolved = with_dimension(
        resolved_hex(catalogue, "6.0", "1.0", "30", "partial"), "shank_diameter", shank_um
    )
    geometry = build_hex_head_fastener(resolved, VISUAL)
    assert geometry.metadata["unthreaded_diameter_mm"] == pytest.approx(shank_um / 1000)
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_visual_preserves_end_chamfer(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["end_chamfer_length_mm"] == pytest.approx(0.8)
    tip = slice_extents(geometry.solid, -30.0 + 0.1)
    assert tip is not None and tip["xlen"] < 6.0
    assert geometry.solid.BoundingBox().zmin == pytest.approx(-30.0)
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_visual_preserves_bearing_and_head_geometry(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["bearing_face_diameter_mm"] == pytest.approx(8.7)
    assert metadata["width_across_flats_mm"] == pytest.approx(10.0)
    assert metadata["ideal_corner_diameter_mm"] == pytest.approx(20 / math.sqrt(3))
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


# --------------------------------------------------------------------------- #
# Short regions, termination and complexity
# --------------------------------------------------------------------------- #


def test_visual_short_region_below_one_pitch_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "end_chamfer_length", 14_900)
    changed = with_angle(changed, "end_chamfer_angle_deg", 5_000)
    with pytest.raises(VisualThreadRegionTooShort) as caught:
        build_hex_head_fastener(changed, VISUAL)
    assert caught.value.code == "visual_thread_region_too_short"
    # The same resolved definition remains buildable in simplified form.
    assert build_hex_head_fastener(changed, SIMPLIFIED).solid.isValid()


def test_visual_region_of_exactly_one_pitch_is_valid(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "end_chamfer_length", 14_000)
    changed = with_angle(changed, "end_chamfer_angle_deg", 5_000)
    geometry = build_hex_head_fastener(changed, VISUAL)
    assert geometry.metadata["visual_groove_count"] == 1
    assert geometry.metadata["visual_tail_length_mm"] == pytest.approx(0.0)
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_visual_non_integer_pitch_count_is_deterministic(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["visual_groove_count"] == 14
    assert metadata["visual_tail_length_mm"] == pytest.approx(0.2)
    assert metadata["visual_region_end_mm"] - metadata["visual_first_groove_center_mm"] > 13


def test_visual_many_groove_configuration_is_supported(catalogue) -> None:
    resolved = resolved_hex(catalogue, "10.0", "1.5", "60", "full")
    resolved = with_length(resolved, 300_000)
    resolved = with_thread_length(resolved, 300_000)
    geometry = build_hex_head_fastener(resolved, VISUAL)
    assert geometry.metadata["visual_groove_count"] == 199
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_visual_complexity_budget_is_enforced(catalogue) -> None:
    with pytest.raises(VisualThreadComplexityExceeded) as caught:
        plan_visual_grooves(10.0, 1.5, 0.0, 601.5)
    assert caught.value.code == "visual_thread_complexity_exceeded"
    assert caught.value.details["limit"] == MAX_VISUAL_GROOVES
    assert caught.value.details["groove_count"] == 401

    allowed = plan_visual_grooves(10.0, 1.5, 0.0, 600.0)
    assert allowed.groove_count == MAX_VISUAL_GROOVES


def test_visual_complexity_error_is_reached_from_the_generator(catalogue) -> None:
    resolved = resolved_hex(catalogue, "10.0", "1.5", "60", "full")
    resolved = with_length(resolved, 1_200_000)
    resolved = with_thread_length(resolved, 1_200_000)
    with pytest.raises(VisualThreadComplexityExceeded):
        build_hex_head_fastener(resolved, VISUAL)


def test_visual_profile_invalid_for_the_diameter_is_refused(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    thread = replace(resolved.thread, diameter_um=1_000, pitch_um=1_000)
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_head_fastener(replace(resolved, thread=thread), VISUAL)


# --------------------------------------------------------------------------- #
# STEP and production safeguards
# --------------------------------------------------------------------------- #


def test_visual_step_round_trip_preserves_geometry(catalogue, tmp_path: Path) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    path = tmp_path / "visual.step"
    report = validate_step_round_trip(geometry.solid, path)
    assert report["ok"] is True
    assert report["candidate"]["solid_count"] == 1
    assert report["candidate"]["valid"] is True
    assert report["candidate"]["volume_mm3"] == pytest.approx(
        report["reference"]["volume_mm3"], rel=1e-6
    )
    assert report["candidate"]["size_mm"] == pytest.approx(
        report["reference"]["size_mm"], abs=1e-6
    )
    assert path.stat().st_size > 1000

    # Independent measurements on the re-imported B-rep, not only on metadata.
    reimported = import_step(path)
    imported_geometry = HexHeadGeometry(reimported, geometry.metadata)
    imported_report = validate_hex_head_geometry(imported_geometry, resolved)
    assert imported_report["ok"], imported_report["problems"]
    root_radius = geometry.metadata["visual_root_diameter_mm"] / 2.0
    roots = sorted(
        (
            band
            for band in cylindrical_bands(reimported)
            if abs(band["radius_mm"] - root_radius) <= 1e-6
        ),
        key=lambda band: band["z_center_mm"],
    )
    assert len(roots) == geometry.metadata["visual_groove_count"]
    assert all(
        b["z_center_mm"] - a["z_center_mm"] == pytest.approx(1.0, abs=1e-6)
        for a, b in zip(roots, roots[1:])
    )
    first_center = roots[0]["z_center_mm"]
    crest = slice_extents(reimported, first_center - 0.5)
    root = slice_extents(reimported, first_center)
    assert crest is not None and root is not None
    assert crest["xlen"] == pytest.approx(6.0, abs=5e-3)
    assert root["xlen"] == pytest.approx(
        geometry.metadata["visual_root_diameter_mm"], abs=5e-3
    )


def test_visual_synthetic_definition_is_still_production_ineligible(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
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
    geometry = build_hex_head_fastener(resolved, VISUAL)
    assert geometry.metadata["production_supported"] is False


def test_visual_runout_is_metadata_only_and_not_applied(catalogue) -> None:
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
    geometry = build_hex_head_fastener(resolved, VISUAL)
    metadata = geometry.metadata
    assert metadata["thread_runout_mm"] == pytest.approx(2.0)
    assert metadata["visual_runout_policy"] == "not_applied_non_functional_visual_profile"
    assert metadata["visual_last_groove_center_mm"] < -15.0
    assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_visual_edges_and_faces_are_not_degenerate(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    solid = build_hex_head_fastener(resolved, VISUAL).solid
    assert all(edge.Length() > 1e-9 for edge in solid.Edges())
    assert all(face.Area() > 1e-9 for face in solid.Faces())


def test_visual_full_thread_without_transition_terminates_at_the_bearing_plane(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "12", "full")
    dimensions = dict(resolved.dimensions)
    dimensions.pop("transition_radius")
    changed = replace(resolved, dimensions=dimensions)
    geometry = build_hex_head_fastener(changed, VISUAL)
    assert geometry.metadata["visual_region_end_mm"] == pytest.approx(0.0)
    assert geometry.metadata["visual_last_groove_center_mm"] < 0.0
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_visual_profile_points_are_distinct_and_continuous() -> None:
    plan = plan_visual_grooves(6.0, 1.0, -29.2, -15.0)
    points = append_visual_profile_points([], plan, 3.0)
    assert len(points) == 2 + 4 * plan.groove_count
    for first, second in zip(points, points[1:]):
        assert first != second
    assert points[0] == pytest.approx((3.0, -29.2))
    assert points[-1] == pytest.approx((3.0, -15.0))


def test_visual_tiny_tail_adjustment_is_recorded(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    changed = with_dimension(resolved, "end_chamfer_length", 4_990)
    changed = with_angle(changed, "end_chamfer_angle_deg", 5_000)
    geometry = build_hex_head_fastener(changed, VISUAL)
    metadata = geometry.metadata
    # Region length is 10.01 pitches; the 0.01-pitch tail is merged into one
    # previous period, leaving 9 grooves and a 1.01-pitch final crest.
    assert metadata["visual_tail_adjusted"] is True
    assert metadata["visual_groove_count"] == 9
    assert metadata["visual_tail_length_mm"] == pytest.approx(1.01)
    assert metadata["visual_tail_policy"] == "merge_one_period_when_tail_below_2_percent_pitch"
    assert validate_hex_head_geometry(geometry, changed)["ok"]


def test_m4_head_chamfer_is_conical_for_both_representations(catalogue) -> None:
    resolved = resolved_hex(catalogue, "4.0", "0.7", "12", "full")
    for options in (SIMPLIFIED, VISUAL):
        geometry = build_hex_head_fastener(resolved, options)
        metadata = geometry.metadata
        assert metadata["bearing_face_diameter_mm"] is None
        assert metadata["head_chamfer_angle_deg"] == pytest.approx(30.0)
        depth = metadata["head_chamfer_depth_mm"]
        assert depth is not None and depth > 0
        top = slice_extents(
            geometry.solid, metadata["head_height_mm"] - 0.01
        )
        mid = slice_extents(
            geometry.solid, metadata["head_height_mm"] - depth / 2.0
        )
        assert top is not None and mid is not None
        assert top["xlen"] == pytest.approx(metadata["width_across_flats_mm"], abs=5e-3)
        assert metadata["width_across_flats_mm"] < mid["ylen"] < metadata["ideal_corner_diameter_mm"]
        assert validate_hex_head_geometry(geometry, resolved)["ok"]


def test_refined_external_visual_profile_actual_faces(catalogue) -> None:
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType

    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    geometry = build_hex_head_fastener(resolved, VISUAL)
    meta = geometry.metadata
    start = meta["visual_region_start_mm"]; end = meta["visual_region_end_mm"]
    root_r = meta["visual_root_diameter_mm"] / 2.0
    crest_r = meta["visual_crest_diameter_mm"] / 2.0
    roots = []; crests = []; flanks = []; angles = []
    for face in geometry.solid.Faces():
        box = face.BoundingBox()
        if box.zmin < start - 0.01 or box.zmax > end + 0.01:
            continue
        adaptor = BRepAdaptor_Surface(face.wrapped)
        kind = adaptor.GetType()
        if kind == GeomAbs_SurfaceType.GeomAbs_Cylinder:
            radius = adaptor.Cylinder().Radius()
            if abs(radius - root_r) < 0.01:
                roots.append(box.zlen)
            elif abs(radius - crest_r) < 0.01:
                crests.append(box.zlen)
        elif kind == GeomAbs_SurfaceType.GeomAbs_Cone:
            radius = adaptor.Cone().RefRadius()
            if root_r - 0.01 <= radius <= crest_r + 0.01:
                flanks.append(box.zlen)
                angles.append(2.0 * (90.0 - abs(math.degrees(adaptor.Cone().SemiAngle()))))
    assert roots and crests and flanks
    assert all(w == pytest.approx(0.25, abs=0.01) for w in roots)
    assert all(w == pytest.approx(0.125, abs=0.01) for w in crests)
    assert all(w == pytest.approx(0.3125, abs=0.01) for w in flanks)
    assert sum(angles) / len(angles) == pytest.approx(60.0, abs=0.2)


def test_external_visual_removed_volume_matches_exact_segment_integration(catalogue) -> None:
    resolved = resolved_hex(catalogue, "6.0", "1.0", "30", "partial")
    simplified = build_hex_head_fastener(resolved, SIMPLIFIED)
    visual = build_hex_head_fastener(resolved, VISUAL)
    meta = visual.metadata
    pitch = meta["visual_groove_pitch_mm"]
    start = meta["visual_region_start_mm"]; end = meta["visual_region_end_mm"]
    crest_r = meta["visual_crest_diameter_mm"] / 2.0
    root_r = meta["visual_root_diameter_mm"] / 2.0
    crest = pitch / 8.0; root = pitch / 4.0; flank = 5.0 * pitch / 16.0
    points = [(crest_r, start)]
    base = start
    for _ in range(meta["visual_groove_count"]):
        points += [(crest_r, base + crest), (root_r, base + crest + flank),
                   (root_r, base + crest + flank + root), (crest_r, base + pitch)]
        base += pitch
    if meta["visual_tail_length_mm"] > 0:
        points.append((crest_r, end))
    removed = 0.0
    for (r1, z1), (r2, z2) in zip(points, points[1:]):
        dz = z2 - z1
        if dz <= 0:
            continue
        removed += math.pi * dz * (crest_r * crest_r - (r1 * r1 + r1 * r2 + r2 * r2) / 3.0)
    measured = simplified.solid.Volume() - visual.solid.Volume()
    assert measured == pytest.approx(removed, rel=1e-8, abs=1e-7)
