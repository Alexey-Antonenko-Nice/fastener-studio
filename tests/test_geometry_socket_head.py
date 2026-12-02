"""Focused tests for the independent cylindrical socket-head generator."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadedSelection,
    HeadGeometry,
    ThreadCoverage,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import (
    InconsistentGeometryDimension,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.geometry.validation import (
    conical_bands,
    inner_section_extents,
    validate_socket_head_geometry,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def socket_resolved(
    catalogue,
    diameter: str = "6.0",
    pitch: str = "1.0",
    length: str = "30",
    coverage: str = "partial",
):
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM(diameter),
            pitch_um=MM(pitch),
            length_um=MM(length),
            thread_coverage=ThreadCoverage(coverage),
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )


def with_dimension(resolved, key: str, value_um: int):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_um=value_um)
    return replace(resolved, dimensions=dimensions)


def without_dimension(resolved, key: str):
    dimensions = dict(resolved.dimensions)
    dimensions.pop(key)
    return replace(resolved, dimensions=dimensions)


def test_supported_classification_and_metadata(catalogue) -> None:
    resolved = socket_resolved(catalogue)
    geometry = build_socket_head_fastener(resolved)
    metadata = geometry.metadata
    assert metadata["generator"] == "socket_head_fastener"
    assert metadata["socket_width_across_flats_mm"] == pytest.approx(5.0)
    assert metadata["socket_width_across_corners_mm"] == pytest.approx(5.7735026919)
    assert metadata["socket_depth_mm"] == pytest.approx(3.0)
    assert metadata["socket_bottom_z_mm"] == pytest.approx(3.0)
    assert metadata["production_supported"] is False
    assert geometry.solid.isValid()
    assert len(geometry.solid.Solids()) == 1


@pytest.mark.parametrize(
    "representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL]
)
def test_full_and_visual_primary_configuration(catalogue, representation) -> None:
    resolved = socket_resolved(catalogue, "6.0", "1.0", "20", "full")
    geometry = build_socket_head_fastener(
        resolved, GeometryOptions(thread_representation=representation)
    )
    report = validate_socket_head_geometry(geometry, resolved)
    assert report["ok"], report["problems"]
    box = geometry.solid.BoundingBox()
    assert box.xlen == pytest.approx(10.0, abs=1e-6)
    assert box.ylen == pytest.approx(10.0, abs=1e-6)
    assert box.zmin == pytest.approx(-20.0, abs=1e-6)
    assert box.zmax == pytest.approx(6.0, abs=1e-6)
    assert geometry.metadata["head_diameter_mm"] == pytest.approx(10.0)
    if representation is ThreadRepresentation.VISUAL:
        assert geometry.metadata["visual_groove_count"] > 0
        assert geometry.metadata["non_helical"] is True


def test_socket_orientation_width_depth_and_flat_bottom(catalogue) -> None:
    resolved = socket_resolved(catalogue)
    geometry = build_socket_head_fastener(resolved)
    inner = inner_section_extents(geometry.solid, 4.5)
    assert inner is not None
    assert inner["xlen"] == pytest.approx(5.0, abs=0.005)
    assert inner["ylen"] == pytest.approx(5.0 * 2 / (3**0.5), abs=0.005)
    assert inner_section_extents(geometry.solid, 3.05) is not None
    assert inner_section_extents(geometry.solid, 2.95) is None
    # The socket is open at the top.
    assert inner_section_extents(geometry.solid, 5.8) is not None


def test_head_and_socket_chamfers_are_present(catalogue) -> None:
    resolved = socket_resolved(catalogue)
    geometry = build_socket_head_fastener(resolved)
    report = validate_socket_head_geometry(geometry, resolved)
    assert report["ok"], report["problems"]
    metadata = geometry.metadata
    assert metadata["head_top_chamfer_radial_mm"] == pytest.approx(0.5)
    assert metadata["head_lower_chamfer_radial_mm"] == pytest.approx(0.3)
    assert metadata["socket_entrance_chamfer_diameter_mm"] == pytest.approx(6.2)
    entrance = inner_section_extents(geometry.solid, 5.999)
    assert entrance is not None
    assert entrance["xlen"] == pytest.approx(6.2, abs=0.02)
    entrance_cones = [b for b in conical_bands(geometry.solid) if b["z_min_mm"] >= 5.59]
    assert entrance_cones
    assert metadata["minimum_remaining_wall_mm"] > 0


@pytest.mark.parametrize("shank_um", [5_500, 6_000, 7_000])
def test_partial_shank_variants(catalogue, shank_um) -> None:
    resolved = with_dimension(socket_resolved(catalogue), "shank_diameter", shank_um)
    geometry = build_socket_head_fastener(resolved)
    assert validate_socket_head_geometry(geometry, resolved)["ok"]
    assert geometry.metadata["unthreaded_diameter_mm"] == pytest.approx(shank_um / 1000)


def test_detailed_representation_is_rejected(catalogue) -> None:
    with pytest.raises(UnsupportedThreadRepresentation):
        GeometryOptions(thread_representation=ThreadRepresentation.DETAILED)


def test_missing_socket_dimension_is_rejected(catalogue) -> None:
    resolved = without_dimension(socket_resolved(catalogue), "drive_recess_depth")
    with pytest.raises(MissingGeometryDimension):
        build_socket_head_fastener(resolved)


@pytest.mark.parametrize(
    ("key", "value_um"),
    [
        ("drive_recess_across_flats", 9_000),  # corners exceed the head
        ("drive_recess_depth", 6_000),          # reaches the bearing plane
    ],
)
def test_invalid_socket_dimensions_are_rejected(catalogue, key, value_um) -> None:
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(with_dimension(socket_resolved(catalogue), key, value_um))


def test_invalid_wall_and_entrance_are_rejected(catalogue) -> None:
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(
            with_dimension(socket_resolved(catalogue), "socket_entrance_chamfer_diameter", 10_000)
        )
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(
            with_dimension(socket_resolved(catalogue), "socket_entrance_chamfer_depth", 3_000)
        )


def test_invalid_lower_chamfer_and_overlap_are_rejected(catalogue) -> None:
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(
            with_dimension(socket_resolved(catalogue), "head_lower_chamfer_radial", 2_000)
        )
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(
            with_dimension(
                with_dimension(socket_resolved(catalogue), "head_top_chamfer_axial", 3_000),
                "head_lower_chamfer_axial",
                3_000,
            )
        )


def test_step_round_trip_preserves_socket_geometry(catalogue, tmp_path: Path) -> None:
    resolved = socket_resolved(catalogue)
    geometry = build_socket_head_fastener(resolved)
    from fastener_studio.export.step import export_step, import_step
    from fastener_studio.geometry.validation import slice_extents

    path = export_step(geometry.solid, tmp_path / "socket.step")
    reimported = import_step(path)
    assert reimported.isValid()
    assert len(reimported.Solids()) == 1
    assert reimported.Volume() == pytest.approx(geometry.solid.Volume(), rel=1e-6)
    before = inner_section_extents(geometry.solid, 4.5)
    after = inner_section_extents(reimported, 4.5)
    assert before is not None and after is not None
    assert after["xlen"] == pytest.approx(before["xlen"], abs=1e-3)
    assert after["ylen"] == pytest.approx(before["ylen"], abs=1e-3)


def test_incomplete_socket_chamfer_pair_is_rejected(catalogue) -> None:
    resolved = without_dimension(socket_resolved(catalogue), "head_top_chamfer_axial")
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(resolved)


def test_unsupported_circular_bearing_is_rejected(catalogue) -> None:
    from fastener_studio.domain.dataset import Dimension

    resolved = socket_resolved(catalogue)
    dimensions = dict(resolved.dimensions)
    dimensions["bearing_face_diameter"] = Dimension(
        key="bearing_face_diameter", unit="mm", nominal=8_700
    )
    dimensions["bearing_face_height"] = Dimension(
        key="bearing_face_height", unit="mm", nominal=500
    )
    with pytest.raises(UnsupportedComponentGeometry):
        build_socket_head_fastener(replace(resolved, dimensions=dimensions))


def test_near_boundary_entrance_chamfer_is_valid(catalogue) -> None:
    resolved = with_dimension(socket_resolved(catalogue), "head_top_chamfer_radial", 900)
    resolved = with_dimension(resolved, "socket_entrance_chamfer_diameter", 7_800)
    geometry = build_socket_head_fastener(resolved)
    report = validate_socket_head_geometry(geometry, resolved)
    assert report["ok"], report["problems"]
    assert geometry.metadata["minimum_remaining_wall_mm"] > 0
    assert geometry.metadata["socket_remaining_wall_mm"] > 0


def test_entrance_breaking_top_rim_is_rejected(catalogue) -> None:
    resolved = with_dimension(socket_resolved(catalogue), "head_top_chamfer_radial", 900)
    resolved = with_dimension(resolved, "socket_entrance_chamfer_diameter", 8_200)
    with pytest.raises(InconsistentGeometryDimension):
        build_socket_head_fastener(resolved)


def test_m4_optional_top_chamfer_can_be_absent_without_invention(catalogue) -> None:
    from fastener_studio.geometry.validation import slice_extents

    resolved = socket_resolved(catalogue, "4.0", "0.7", "12", "full")
    without = without_dimension(
        without_dimension(resolved, "head_top_chamfer_radial"),
        "head_top_chamfer_axial",
    )
    geometry = build_socket_head_fastener(without)
    report = validate_socket_head_geometry(geometry, without)
    assert report["ok"], report["problems"]
    assert geometry.metadata["head_top_chamfer_radial_mm"] is None
    top = slice_extents(geometry.solid, 4.0 - 0.001)
    assert top is not None
    assert top["xlen"] == pytest.approx(7.0, abs=0.01)


def test_m5_socket_has_six_continuous_walls_below_entrance(catalogue) -> None:
    resolved = socket_resolved(catalogue, "5.0", "0.8", "16", "full")
    geometry = build_socket_head_fastener(resolved)
    report = validate_socket_head_geometry(geometry, resolved)
    assert report["ok"], report["problems"]
    assert geometry.metadata["socket_entrance_chamfer_diameter_mm"] == pytest.approx(5.2)
    for z in (2.6, 3.1, 3.6, 4.1, 4.5):
        inner = inner_section_extents(geometry.solid, z)
        assert inner is not None
        assert inner["xlen"] == pytest.approx(4.0, abs=0.005)
        assert inner["ylen"] == pytest.approx(4.0 * 2 / (3**0.5), abs=0.005)
    socket_walls = [
        f
        for f in geometry.solid.Faces()
        if f.geomType() == "PLANE"
        and f.BoundingBox().zmin >= 2.5 - 1e-4
        and f.BoundingBox().zmax <= 5.0 + 1e-4
        and f.BoundingBox().zmax - f.BoundingBox().zmin > 0.05
    ]
    assert len(socket_walls) == 6


def test_entrance_cone_base_has_no_circular_shoulder(catalogue) -> None:
    resolved = socket_resolved(catalogue)
    geometry = build_socket_head_fastener(resolved)
    metadata = geometry.metadata
    base = metadata["socket_entrance_cone_base_radius_mm"]
    assert base < metadata["socket_width_across_flats_mm"] / 2.0
    # Just above the cone base the section must still be bounded by the hex
    # corners in Y, not by a circular shoulder.
    just_above = inner_section_extents(geometry.solid, 5.61)
    assert just_above is not None
    assert just_above["ylen"] == pytest.approx(5.0 * 2 / (3**0.5), abs=0.01)
    assert just_above["xlen"] < just_above["ylen"]
    at_top = inner_section_extents(geometry.solid, 5.999)
    assert at_top is not None
    assert at_top["xlen"] == pytest.approx(6.2, abs=0.02)


def test_optional_socket_entrance_can_be_absent(catalogue) -> None:
    resolved = socket_resolved(catalogue, "5.0", "0.8", "16", "full")
    for key in ("socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth"):
        resolved = without_dimension(resolved, key)
    geometry = build_socket_head_fastener(resolved)
    assert geometry.metadata["socket_entrance_chamfer_diameter_mm"] is None
    top = inner_section_extents(geometry.solid, 4.999)
    assert top is not None
    assert top["xlen"] == pytest.approx(4.0, abs=0.005)
    assert validate_socket_head_geometry(geometry, resolved)["ok"]


def test_representative_entrance_cone_angles_are_consistent(catalogue) -> None:
    configs = [
        ("4.0", "0.7", "12", "full"),
        ("5.0", "0.8", "16", "full"),
        ("6.0", "1.0", "20", "full"),
        ("6.0", "1.0", "30", "partial"),
        ("8.0", "1.25", "40", "partial"),
        ("10.0", "1.5", "60", "partial"),
    ]
    angles = []
    for diameter, pitch, length, coverage in configs:
        resolved = socket_resolved(catalogue, diameter, pitch, length, coverage)
        geometry = build_socket_head_fastener(resolved)
        assert geometry.metadata["socket_entrance_chamfer_diameter_mm"] is not None
        assert geometry.metadata["socket_entrance_cone_policy"] == "terminates_inside_inscribed_radius"
        angles.append(geometry.metadata["socket_entrance_cone_angle_deg"])
    assert max(angles) - min(angles) < 0.05


def test_m4_m5_entrance_sections_follow_declared_cone(catalogue) -> None:
    import math

    cases = [
        ("4.0", "0.7", "12", "full"),
        ("5.0", "0.8", "16", "full"),
    ]
    for diameter, pitch, length, coverage in cases:
        for representation in (ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL):
            resolved = socket_resolved(catalogue, diameter, pitch, length, coverage)
            geometry = build_socket_head_fastener(
                resolved, GeometryOptions(thread_representation=representation)
            )
            metadata = geometry.metadata
            s = metadata["socket_width_across_flats_mm"]
            opening = metadata["socket_entrance_chamfer_diameter_mm"]
            depth = metadata["socket_entrance_chamfer_depth_mm"]
            top = metadata["head_height_mm"]
            base = top - depth
            r_base = s / 2.0 - 0.001
            r_top = opening / 2.0
            for z_center in (base + 0.01, base + depth / 2.0, top - 0.01):
                # inner_section_extents samples the lower slab face.
                z = z_center - 0.001
                cone_diameter = 2.0 * (r_base + (r_top - r_base) * (z - base) / depth)
                expected_x = max(s, cone_diameter)
                expected_y = max(2.0 * s / math.sqrt(3.0), cone_diameter)
                section = inner_section_extents(geometry.solid, z_center)
                assert section is not None
                assert section["xlen"] == pytest.approx(expected_x, abs=0.002)
                assert section["ylen"] == pytest.approx(expected_y, abs=0.002)
