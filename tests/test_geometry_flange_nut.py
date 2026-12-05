"""CAD tests for the synthetic smooth-flange hexagonal nut."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import NutGeometry, NutSelection
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import InconsistentGeometryDimension
from fastener_studio.geometry.generation import generate_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import (
    inner_section_extents,
    slice_extents,
    validate_step_round_trip,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um
PITCH = {
    ("4", "0.7"): "4", ("6", "1"): "6", ("10", "1.5"): "10",
    ("10", "1.25"): "10", ("12", "1.75"): "12", ("16", "2"): "16",
}


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def selection(size="6", pitch="1", standard="9094"):
    return NutSelection(
        geometry=NutGeometry.FLANGED,
        diameter_um=MM(size),
        pitch_um=MM(pitch),
        standard_preference=StandardPreference("SYNTH", standard),
    )


def build(catalogue, size="6", pitch="1", rep=ThreadRepresentation.SIMPLIFIED, standard="9094"):
    result = generate_fastener(
        resolve(catalogue, selection(size, pitch, standard)),
        GeometryOptions(thread_representation=rep),
        GenerationPolicy.DEVELOPMENT,
    )
    return result


@pytest.mark.parametrize("size,pitch", [("4", "0.7"), ("6", "1"), ("10", "1.5"), ("10", "1.25"), ("12", "1.75"), ("16", "2")])
@pytest.mark.parametrize("rep", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL])
def test_flange_nut_contract(catalogue, size, pitch, rep):
    result = build(catalogue, size, pitch, rep)
    box = result.solid.BoundingBox()
    meta = result.metadata
    assert meta["nut_form"] == "flanged"
    assert len(result.solid.Solids()) == 1
    assert len(result.solid.Shells()) == 1
    assert result.solid.isValid()
    assert math.isfinite(result.solid.Volume()) and result.solid.Volume() > 0
    assert box.zmin == pytest.approx(0.0)
    assert box.zmax == pytest.approx(meta["nut_height_mm"])
    assert box.xlen == pytest.approx(meta["flange_diameter_mm"])
    assert box.ylen == pytest.approx(meta["flange_diameter_mm"])
    assert result.validation["family"]["ok"], result.validation["family"]["problems"]


def test_flange_cone_and_wrench_sections(catalogue):
    result = build(catalogue, "6", "1")
    meta = result.metadata
    solid = result.solid
    thickness = meta["flange_thickness_mm"]
    diameter = meta["flange_diameter_mm"]
    across = meta["width_across_flats_mm"]
    angle = meta["flange_upper_angle_deg"]
    cone_flat = meta["flange_cone_flat_intersection_z_mm"]
    cone_corner = meta["flange_cone_corner_intersection_z_mm"]
    assert angle == pytest.approx(20.0)
    sample = slice_extents(solid, thickness / 2.0)
    assert sample is not None
    assert sample["xlen"] == pytest.approx(diameter, abs=0.02)
    hex_sample = slice_extents(solid, cone_flat + 0.15)
    assert hex_sample is not None
    assert hex_sample["xlen"] == pytest.approx(across, abs=0.02)
    corner_sample = slice_extents(solid, cone_corner + 0.15)
    assert corner_sample is not None
    assert corner_sample["ylen"] == pytest.approx(2.0 * across / math.sqrt(3.0), abs=0.03)
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType

    cone_angles = []
    for face in solid.Faces():
        if face.geomType() != "CONE":
            continue
        box = face.BoundingBox()
        if abs(box.zmin - thickness) <= 1e-4:
            cone_angles.append(abs(math.degrees(BRepAdaptor_Surface(face.wrapped).Cone().SemiAngle())))
    assert max(cone_angles) == pytest.approx(90.0 - angle, abs=0.5)
    effective = meta["effective_wrenching_height_mm"]
    assert effective == pytest.approx(meta["nut_height_mm"] - cone_flat - meta["nut_top_chamfer_axial_mm"])
    assert effective > 0


def test_planar_flange_support(catalogue):
    r = resolve(catalogue, selection("6", "1"))
    dims = dict(r.dimensions)
    dims["flange_upper_angle_deg"] = replace(dims["flange_upper_angle_deg"], value_mdeg=0)
    result = generate_fastener(
        replace(r, dimensions=dims), policy=GenerationPolicy.DEVELOPMENT
    )
    assert result.metadata["flange_upper_angle_deg"] == 0.0
    top_faces = [
        face for face in result.solid.Faces()
        if face.geomType() == "PLANE"
        and abs(face.BoundingBox().zmin - result.metadata["flange_thickness_mm"]) <= 1e-6
        and abs(face.BoundingBox().zmax - result.metadata["flange_thickness_mm"]) <= 1e-6
    ]
    assert top_faces


def test_simplified_and_visual_internal_threads(catalogue):
    simplified = build(catalogue, "6", "1")
    visual = build(catalogue, "6", "1", ThreadRepresentation.VISUAL)
    d1 = simplified.metadata["basic_internal_minor_diameter_mm"]
    inner = inner_section_extents(simplified.solid, simplified.metadata["nut_height_mm"] / 2.0)
    assert inner is not None
    assert inner["xlen"] == pytest.approx(d1, abs=0.005)
    assert visual.solid.Volume() < simplified.solid.Volume()
    assert visual.metadata["visual_internal_root_diameter_mm"] == pytest.approx(6.0)
    assert visual.metadata["visual_internal_crest_diameter_mm"] == pytest.approx(d1)


def test_bore_entrances_are_open_through_the_flange(catalogue):
    result = build(catalogue, "6", "1")
    meta = result.metadata
    lower = inner_section_extents(result.solid, 0.001)
    upper = inner_section_extents(result.solid, meta["nut_height_mm"] - 0.001)
    assert lower is not None and upper is not None
    assert lower["xlen"] == pytest.approx(meta["bore_lower_entrance_diameter_mm"], abs=0.02)
    assert upper["xlen"] == pytest.approx(meta["bore_upper_entrance_diameter_mm"], abs=0.02)
    bearing_outer = slice_extents(result.solid, 0.001)
    assert bearing_outer is not None
    assert bearing_outer["xlen"] > lower["xlen"]


def test_m8_flanged_fixture_is_supported(catalogue):
    result = build(catalogue, "8", "1.25", standard="9032")
    assert result.metadata["nut_form"] == "flanged"
    assert result.solid.BoundingBox().xlen == pytest.approx(17.0)


def test_invalid_flange_nut_dimensions_are_rejected(catalogue):
    base = resolve(catalogue, selection("6", "1"))

    def changed(key, value_um=None, value_mdeg=None):
        dims = dict(base.dimensions)
        if value_um is not None:
            dims[key] = replace(dims[key], value_um=value_um)
        else:
            dims[key] = replace(dims[key], value_mdeg=value_mdeg)
        return replace(base, dimensions=dims)

    cases = [
        ("flange_diameter", 11000, None),
        ("flange_thickness", 0, None),
        ("flange_thickness", 8000, None),
        ("flange_upper_angle_deg", None, -1000),
        ("flange_upper_angle_deg", None, 80000),
        ("nut_height", 1000, None),
    ]
    for key, value_um, value_mdeg in cases:
        with pytest.raises(InconsistentGeometryDimension):
            build_hex_nut_from_resolved(changed(key, value_um, value_mdeg))


def test_requested_ordinary_bottom_chamfer_is_rejected(catalogue):
    from fastener_studio.domain.resolved import ResolvedDimension
    from fastener_studio.geometry.hex_nut import build_hex_nut

    base = resolve(catalogue, selection("6", "1"))
    dims = dict(base.dimensions)
    for key in ("nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial"):
        dims[key] = ResolvedDimension(
            key=key, kind="length", value_um=300, value_mdeg=None,
            source="nominal", modelling=None,
        )
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(replace(base, dimensions=dims))


def build_hex_nut_from_resolved(resolved):
    from fastener_studio.geometry.hex_nut import build_hex_nut

    return build_hex_nut(resolved)


def test_flange_nut_step_round_trip(catalogue, tmp_path):
    result = build(catalogue, "10", "1.5", ThreadRepresentation.VISUAL)
    report = validate_step_round_trip(result.solid, tmp_path / "flange-nut.step")
    assert report["ok"], report


def test_existing_normal_nut_still_builds(catalogue):
    selected = NutSelection(
        geometry=NutGeometry.HEX,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        standard_preference=StandardPreference("SYNTH", "9076"),
    )
    result = generate_fastener(resolve(catalogue, selected), policy=GenerationPolicy.DEVELOPMENT)
    assert result.metadata["nut_form"] == "normal"
    assert len(result.solid.Solids()) == 1


def test_m8_flange_nut_top_chamfer_and_bore_entrances(catalogue):
    result = build(catalogue, "8", "1.25", standard="9032")
    meta = result.metadata
    assert meta["nut_top_chamfer_radial_mm"] == pytest.approx(0.4)
    assert meta["nut_top_chamfer_axial_mm"] == pytest.approx(0.4)
    top_cones = []
    for face in result.solid.Faces():
        if face.geomType() != "CONE":
            continue
        box = face.BoundingBox()
        if box.zmin >= meta["nut_height_mm"] - 0.4 - 1e-4:
            top_cones.append(face)
    assert top_cones
    upper = inner_section_extents(result.solid, meta["nut_height_mm"] - 0.001)
    lower = inner_section_extents(result.solid, 0.001)
    assert upper is not None and lower is not None
    assert upper["xlen"] == pytest.approx(meta["bore_upper_entrance_diameter_mm"], abs=0.02)
    assert lower["xlen"] == pytest.approx(meta["bore_lower_entrance_diameter_mm"], abs=0.02)


def test_all_representative_flange_nuts_declare_chamfers(catalogue):
    for dataset_id in ("synth-flange-nut-9094", "synth-nut-9032"):
        dataset = next(d for d in catalogue if d.dataset_id == dataset_id)
        for size in dataset.sizes:
            assert {
                "nut_top_chamfer_radial", "nut_top_chamfer_axial",
                "bore_upper_entrance_diameter", "bore_upper_entrance_depth",
                "bore_lower_entrance_diameter", "bore_lower_entrance_depth",
            } <= set(size.dimensions)


def test_corrected_assembly_orientation_and_placement(catalogue):
    from fastener_studio.domain.classification import DriveType, HeadGeometry, HeadedSelection, ThreadCoverage

    def bolt(size, length, pitch):
        selected = HeadedSelection(
            head=HeadGeometry.FLANGED_HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM(size),
            pitch_um=MM(pitch),
            length_um=MM(length),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9090"),
        )
        return generate_fastener(resolve(catalogue, selected), policy=GenerationPolicy.DEVELOPMENT).solid

    def make_nut(size, pitch):
        return build(catalogue, size, pitch, standard="9032" if size == "8" else "9094").solid

    for size, length, pitch, g in (
        ("6", "20", "1", 6.0),
        ("8", "20", "1.25", 6.0),
        ("16", "40", "2", 12.0),
    ):
        bolt_shape = bolt(size, length, pitch)
        nut_shape = make_nut(size, pitch)
        m = nut_shape.BoundingBox().zmax
        placed = nut_shape.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, -g))
        box = placed.BoundingBox()
        assert box.zmax == pytest.approx(-g)
        assert box.zmin == pytest.approx(-g - m)
        assert -float(length) < box.zmin
        bolt_bearing_normals = []
        nut_bearing_normals = []
        for face in bolt_shape.Faces():
            b = face.BoundingBox()
            if face.geomType() == "PLANE" and abs(b.zmin) <= 1e-6 and abs(b.zmax) <= 1e-6:
                bolt_bearing_normals.append(face.normalAt().z)
        for face in placed.Faces():
            b = face.BoundingBox()
            if face.geomType() == "PLANE" and abs(b.zmax + g) <= 1e-6 and abs(b.zmin + g) <= 1e-6:
                nut_bearing_normals.append(face.normalAt().z)
        assert bolt_bearing_normals and nut_bearing_normals
        assert max(bolt_bearing_normals) < 0
        assert min(nut_bearing_normals) > 0


def test_intentionally_plain_flange_nut_remains_supported(catalogue):
    r = resolve(catalogue, selection("6", "1"))
    dims = {
        key: value for key, value in r.dimensions.items()
        if not key.startswith(("nut_top_chamfer", "bore_upper_entrance", "bore_lower_entrance"))
    }
    from fastener_studio.geometry.hex_nut import build_hex_nut

    geometry = build_hex_nut(replace(r, dimensions=dims))
    assert geometry.metadata["nut_top_chamfer_axial_mm"] is None
    assert geometry.metadata["bore_upper_entrance_diameter_mm"] is None
    assert len(geometry.solid.Solids()) == 1
