"""CAD tests for the synthetic smooth-flange hexagonal bolt."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    ThreadCoverage,
)
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import InconsistentGeometryDimension
from fastener_studio.geometry.generation import generate_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import (
    slice_extents,
    validate_step_round_trip,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um
PITCH = {"4": "0.7", "6": "1", "8": "1.25", "10": "1.5", "12": "1.75", "16": "2"}
LENGTHS = {
    ("4", "full"): "12",
    ("4", "partial"): "16",
    ("6", "full"): "20",
    ("6", "partial"): "25",
    ("8", "full"): "20",
    ("8", "partial"): "25",
    ("10", "full"): "25",
    ("10", "partial"): "30",
    ("12", "full"): "30",
    ("12", "partial"): "40",
    ("16", "full"): "40",
    ("16", "partial"): "50",
}


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def resolved(catalogue, size="6", coverage="full", length=None):
    coverage_enum = ThreadCoverage(coverage)
    if length is None:
        length = LENGTHS[(size, coverage)]
    return resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.FLANGED_HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM(size),
            pitch_um=MM(PITCH[size]),
            length_um=MM(length),
            thread_coverage=coverage_enum,
            standard_preference=StandardPreference("SYNTH", "9090"),
        ),
        require_production=False,
    )


def build(catalogue, size="6", coverage="full", rep=ThreadRepresentation.SIMPLIFIED, length=None):
    resolved_fastener = resolved(catalogue, size, coverage, length)
    return generate_fastener(
        resolved_fastener,
        GeometryOptions(thread_representation=rep),
        GenerationPolicy.DEVELOPMENT,
    )


@pytest.mark.parametrize("size", ["4", "6", "8", "10", "12", "16"])
@pytest.mark.parametrize("coverage", ["full", "partial"])
@pytest.mark.parametrize("rep", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_flange_bolt_contract(catalogue, size, coverage, rep):
    result = build(catalogue, size, coverage, rep)
    box = result.solid.BoundingBox()
    assert len(result.solid.Solids()) == 1
    assert len(result.solid.Shells()) == 1
    assert result.solid.isValid()
    assert math.isfinite(result.solid.Volume()) and result.solid.Volume() > 0
    assert box.zmin == pytest.approx(-float(LENGTHS[(size, coverage)]))
    assert box.zmax == pytest.approx(result.metadata["head_height_mm"])
    assert box.xlen == pytest.approx(result.metadata["flange_diameter_mm"])
    assert box.ylen == pytest.approx(result.metadata["flange_diameter_mm"])
    assert result.metadata["head_geometry"] == "flanged_hex"
    assert result.metadata["flange_thickness_mm"] > 0
    assert result.metadata["head_height_mm"] > result.metadata["flange_thickness_mm"]
    assert result.validation["family"]["ok"], result.validation["family"]["problems"]


def test_actual_flange_dimensions_and_planar_bearing_surface(catalogue):
    result = build(catalogue, "6", "full", length="16")
    solid = result.solid
    meta = result.metadata
    diameter = meta["flange_diameter_mm"]
    thickness = meta["flange_thickness_mm"]
    across = meta["width_across_flats_mm"]
    sample = slice_extents(solid, thickness / 2.0)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(diameter, abs=0.01)
    assert sample["ylen"] == pytest.approx(diameter, abs=0.01)
    hex_sample = slice_extents(solid, thickness + 0.1)
    assert hex_sample is not None
    assert hex_sample["xlen"] == pytest.approx(across, abs=0.01)
    assert meta["flange_upper_angle_deg"] == pytest.approx(0.0)
    planar_z = [
        face.Area()
        for face in solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin) <= 1e-6
        and abs(face.BoundingBox().zmax) <= 1e-6
    ]
    assert planar_z
    top_faces = [
        face for face in solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin - thickness) <= 1e-6
        and abs(face.BoundingBox().zmax - thickness) <= 1e-6
    ]
    assert top_faces


def test_conical_flange_actual_surface_and_wrenching_sections(catalogue):
    result = build(catalogue, "6", "full")
    solid = result.solid
    meta = result.metadata
    angle = meta["flange_upper_angle_deg"]
    thickness = meta["flange_thickness_mm"]
    diameter = meta["flange_diameter_mm"]
    across = meta["width_across_flats_mm"]
    ideal_corner = 2.0 * across / math.sqrt(3.0)
    assert angle == pytest.approx(20.0)
    assert meta["flange_cone_apex_z_mm"] == pytest.approx(
        thickness + diameter / 2.0 * math.tan(math.radians(angle))
    )
    cone_flat_z = meta["flange_cone_flat_intersection_z_mm"]
    cone_corner_z = meta["flange_cone_corner_intersection_z_mm"]
    assert cone_flat_z > thickness
    assert cone_corner_z > thickness
    chamfer_depth = meta["head_chamfer_depth_mm"]
    effective_wrenching_height = meta["head_height_mm"] - cone_flat_z - chamfer_depth
    assert effective_wrenching_height > 0
    assert effective_wrenching_height == pytest.approx(6.5 - cone_flat_z - chamfer_depth)
    # Horizontal sections immediately above the cone/hex intersection expose
    # the across-flats and ideal-corner extents.
    flat_section = slice_extents(solid, cone_flat_z + 0.15)
    assert flat_section is not None
    assert flat_section["xlen"] == pytest.approx(across, abs=0.02)
    corner_section = slice_extents(solid, cone_corner_z + 0.15)
    assert corner_section is not None
    assert corner_section["ylen"] == pytest.approx(ideal_corner, abs=0.03)
    bearing_faces = [
        face for face in solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin) <= 1e-6
        and abs(face.BoundingBox().zmax) <= 1e-6
    ]
    assert bearing_faces
    import cadquery as cq

    flats_section = solid.intersect(
        cq.Solid.makeBox(100, 0.12, 100).translate((-50, -0.06, -50))
    )
    corners_section = solid.intersect(
        cq.Solid.makeBox(0.12, 100, 100).translate((-0.06, -50, -50))
    )
    assert flats_section.BoundingBox().xlen == pytest.approx(diameter, abs=0.02)
    assert corners_section.BoundingBox().ylen == pytest.approx(diameter, abs=0.02)
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType

    cone_angles = [
        abs(math.degrees(BRepAdaptor_Surface(face.wrapped).Cone().SemiAngle()))
        for face in solid.Faces()
        if BRepAdaptor_Surface(face.wrapped).GetType() == GeomAbs_SurfaceType.GeomAbs_Cone
    ]
    assert max(cone_angles) == pytest.approx(90.0 - angle, abs=0.5)


def test_zero_angle_planar_flange_is_backward_compatible(catalogue):
    # Dedicated historical regression case: M6 x 16, k=6.0, planar flange.
    base = resolved(catalogue, "6", length="16")
    planar = generate_fastener(base, policy=GenerationPolicy.DEVELOPMENT)
    assert planar.metadata["head_height_mm"] == pytest.approx(6.0)
    assert planar.metadata["length_mm"] == pytest.approx(16.0)
    assert planar.metadata["flange_upper_angle_deg"] == 0.0
    assert planar.metadata["flange_upper_surface"] == "planar_annular_shoulder"
    assert planar.solid.Volume() == pytest.approx(1023.5743366047881, abs=1e-6)
    top_faces = [
        face for face in planar.solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin - planar.metadata["flange_thickness_mm"]) <= 1e-6
        and abs(face.BoundingBox().zmax - planar.metadata["flange_thickness_mm"]) <= 1e-6
    ]
    assert top_faces


def test_m16_wrench_size_comparison(catalogue):
    widths = {}
    for standard, width in (("9090", 24.0), ("9091", 21.0), ("9092", 22.0)):
        selected = resolve(
            catalogue,
            HeadedSelection(
                head=HeadGeometry.FLANGED_HEX,
                drive=DriveType.EXTERNAL_HEX,
                diameter_um=MM("16"),
                pitch_um=MM("2"),
                length_um=MM("40"),
                thread_coverage=ThreadCoverage.FULL,
                standard_preference=StandardPreference("SYNTH", standard),
            ),
            require_production=False,
        )
        result = generate_fastener(selected, policy=GenerationPolicy.DEVELOPMENT)
        assert result.metadata["width_across_flats_mm"] == width
        assert result.solid.BoundingBox().xlen == pytest.approx(30.0)
        sample = slice_extents(
            result.solid, result.metadata["flange_cone_flat_intersection_z_mm"] + 0.2
        )
        assert sample is not None
        assert sample["xlen"] == pytest.approx(width, abs=0.02)
        widths[width] = result.solid.Volume()
    assert set(widths) == {21.0, 22.0, 24.0}
    assert len(set(round(value, 6) for value in widths.values())) == 3


def test_full_and_partial_coverage_are_distinct(catalogue):
    full = build(catalogue, "6", "full")
    partial = build(catalogue, "6", "partial")
    assert full.metadata["thread_coverage"] == "full"
    assert partial.metadata["thread_coverage"] == "partial"
    assert partial.metadata["threaded_length_mm"] == pytest.approx(12.0)
    assert partial.metadata["unthreaded_length_mm"] == pytest.approx(13.0)
    assert full.metadata["unthreaded_length_mm"] == pytest.approx(0.0)
    assert full.solid.Volume() != pytest.approx(partial.solid.Volume())


def test_flanged_bolt_step_round_trip(catalogue, tmp_path):
    result = build(catalogue, "10", "partial", ThreadRepresentation.VISUAL)
    report = validate_step_round_trip(result.solid, tmp_path / "flange.step")
    assert report["ok"], report


def test_invalid_flange_dimensions_are_rejected(catalogue):
    base = resolved(catalogue, "6")

    def changed(key, value_um):
        dims = dict(base.dimensions)
        dims[key] = replace(dims[key], value_um=value_um)
        return replace(base, dimensions=dims)

    def changed_angle(value_mdeg):
        dims = dict(base.dimensions)
        dims["flange_upper_angle_deg"] = replace(
            dims["flange_upper_angle_deg"], value_mdeg=value_mdeg
        )
        return replace(base, dimensions=dims)

    for angle in (-1000, 81000, 80000):
        with pytest.raises(InconsistentGeometryDimension):
            generate_fastener(changed_angle(angle), policy=GenerationPolicy.DEVELOPMENT)

    for key, value in (
        ("flange_diameter", 11000),
        ("flange_diameter", 6000),
        ("flange_thickness", 0),
        ("flange_thickness", 6000),
        ("head_height", 1000),
        ("transition_radius", 7000),
    ):
        with pytest.raises(InconsistentGeometryDimension):
            generate_fastener(changed(key, value), policy=GenerationPolicy.DEVELOPMENT)


def test_existing_hex_bolt_still_builds(catalogue):
    hex_selection = HeadedSelection(
        head=HeadGeometry.HEX,
        drive=DriveType.EXTERNAL_HEX,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9060"),
    )
    result = generate_fastener(resolve(catalogue, hex_selection), policy=GenerationPolicy.DEVELOPMENT)
    assert result.family == "hex_head"
    assert len(result.solid.Solids()) == 1
