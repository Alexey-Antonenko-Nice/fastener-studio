"""Tests for the independent hexagonal nut generator."""

from __future__ import annotations

from dataclasses import replace
import math
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import NutSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.errors import (
    InconsistentGeometryDimension,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.errors import VisualThreadRegionTooShort
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import (
    inner_section_extents,
    slice_extents,
    validate_hex_nut_geometry,
    validate_step_round_trip,
)
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


def nut_resolved(catalogue, diameter="6", pitch="1.0", geometry="hex"):
    return resolve(
        catalogue,
        NutSelection(
            geometry=geometry,
            diameter_um=MM(diameter),
            pitch_um=MM(pitch),
            standard_preference=StandardPreference("SYNTH", "9076"),
        ),
    )


def with_dimension(resolved, key, value_um):
    dimensions = dict(resolved.dimensions)
    dimensions[key] = replace(dimensions[key], value_um=value_um)
    return replace(resolved, dimensions=dimensions)


def without_dimensions(resolved, keys):
    dimensions = dict(resolved.dimensions)
    for key in keys:
        dimensions.pop(key)
    return replace(resolved, dimensions=dimensions)


@pytest.mark.parametrize(
    ("diameter", "pitch", "geometry", "series"),
    [
        ("3", "0.5", "hex", "normal"),
        ("4", "0.7", "hex", "normal"),
        ("5", "0.8", "hex", "normal"),
        ("6", "1.0", "hex", "normal"),
        ("6", "1.0", "thin_hex", "thin"),
        ("8", "1.25", "hex", "normal"),
        ("10", "1.5", "hex", "normal"),
        ("10", "1.5", "thin_hex", "thin"),
        ("12", "1.75", "hex", "normal"),
        ("10", "1.25", "hex", "normal"),
    ],
)
@pytest.mark.parametrize(
    "representation", [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL]
)
def test_nut_forms_and_representations(catalogue, diameter, pitch, geometry, series, representation):
    resolved = nut_resolved(catalogue, diameter, pitch, geometry)
    nut = build_hex_nut(resolved, GeometryOptions(thread_representation=representation))
    report = validate_hex_nut_geometry(nut, resolved)
    assert report["ok"], report["problems"]
    assert nut.metadata["nut_form"] == series
    assert nut.metadata["thread_representation"] == representation.value
    assert nut.solid.isValid()
    assert len(nut.solid.Solids()) == 1
    box = nut.solid.BoundingBox()
    assert box.zmin == pytest.approx(0.0, abs=1e-6)
    assert box.zmax == pytest.approx(nut.metadata["nut_height_mm"], abs=1e-6)
    assert box.xlen == pytest.approx(nut.metadata["width_across_flats_mm"], abs=1e-6)
    assert box.ylen == pytest.approx(nut.metadata["ideal_corner_diameter_mm"], abs=1e-6)


def test_analytical_volume_for_plain_simplified_and_visual_nuts(catalogue):
    for geometry, representation in (
        ("hex", ThreadRepresentation.SIMPLIFIED),
        ("hex", ThreadRepresentation.VISUAL),
    ):
        resolved = nut_resolved(catalogue, "6", "1.0", geometry)
        # Remove optional features so the independent reference is exact.
        resolved = without_dimensions(
            resolved,
            [
                "nut_top_chamfer_radial", "nut_top_chamfer_axial",
                "nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial",
                "bore_upper_entrance_diameter", "bore_upper_entrance_depth",
                "bore_lower_entrance_diameter", "bore_lower_entrance_depth",
            ],
        )
        nut = build_hex_nut(resolved, GeometryOptions(thread_representation=representation))
        assert nut.metadata["analytical_volume_mm3"] is not None
        assert nut.solid.Volume() == pytest.approx(nut.metadata["analytical_volume_mm3"], rel=1e-8)
        assert validate_hex_nut_geometry(nut, resolved)["ok"]


def test_simplified_minor_bore_and_visual_bore(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    simplified = build_hex_nut(resolved)
    visual = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    inner = inner_section_extents(simplified.solid, simplified.metadata["nut_height_mm"] / 2)
    assert inner is not None
    assert inner["xlen"] == pytest.approx(simplified.metadata["basic_internal_minor_diameter_mm"], abs=0.005)
    assert visual.solid.Volume() < simplified.solid.Volume()
    assert visual.metadata["visual_bore_max_diameter_mm"] == pytest.approx(6.0)
    assert visual.metadata["visual_bore_min_diameter_mm"] == pytest.approx(
        visual.metadata["basic_internal_minor_diameter_mm"]
    )


def test_flanged_nut_form_is_supported(catalogue) -> None:
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="flanged",
            diameter_um=MM("8"),
            pitch_um=MM("1.25"),
            standard_preference=StandardPreference("SYNTH", "9032"),
        ),
    )
    geometry = build_hex_nut(resolved)
    assert geometry.metadata["nut_form"] == "flanged"
    assert len(geometry.solid.Solids()) == 1


def test_detailed_nut_thread_representation_is_rejected(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    with pytest.raises(UnsupportedThreadRepresentation):
        GeometryOptions(thread_representation=ThreadRepresentation.DETAILED)


def test_missing_dimension_and_invalid_dimensions(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    with pytest.raises(MissingGeometryDimension):
        build_hex_nut(without_dimensions(resolved, ["nut_height"]))
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(with_dimension(resolved, "width_across_flats", 5_000))
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(with_dimension(resolved, "nut_height", 0))


def test_invalid_chamfer_and_entrance_interactions(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(with_dimension(resolved, "bore_upper_entrance_diameter", 4_000))
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(with_dimension(resolved, "bore_upper_entrance_depth", 5_000))
    with pytest.raises(InconsistentGeometryDimension):
        build_hex_nut(with_dimension(resolved, "nut_top_chamfer_radial", 5_000))


def test_step_round_trip_preserves_nut(catalogue, tmp_path: Path) -> None:
    resolved = nut_resolved(catalogue, "8", "1.25", "hex")
    nut = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    report = validate_step_round_trip(nut.solid, tmp_path / "nut.step")
    assert report["ok"]
    assert report["size_bytes"] > 0


def test_simplified_m6_assembly_interference_is_documented(catalogue) -> None:
    from fastener_studio.domain.classification import (
        DriveType, HeadedSelection, HeadGeometry, ThreadCoverage, WasherSelection,
    )
    from fastener_studio.geometry.hex_head import build_hex_head_fastener
    from fastener_studio.geometry.washer import build_plain_washer

    bolt_resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.HEX, drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6"), pitch_um=MM("1.0"), length_um=MM("20"),
            thread_coverage=ThreadCoverage("full"),
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )
    washer_resolved = resolve(
        catalogue,
        WasherSelection(
            geometry="flat", diameter_um=MM("6"), form="A",
            standard_preference=StandardPreference("SYNTH", "9075"),
        ),
    )
    nut_resolved_m6 = nut_resolved(catalogue, "6", "1.0", "hex")
    bolt = build_hex_head_fastener(bolt_resolved).solid
    washer = build_plain_washer(washer_resolved).solid
    nut = build_hex_nut(nut_resolved_m6).solid
    washer = washer.translate((0, 0, -washer.BoundingBox().zmax))
    nut = nut.translate((0, 0, -1.6 - nut.BoundingBox().zmax))
    assert bolt.intersect(washer).Volume() < 1e-6
    assert washer.intersect(nut).Volume() < 1e-6
    assert bolt.intersect(nut).Volume() > 1e-3


def test_visual_internal_profile_has_expected_crest_and_root(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    nut = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    meta = nut.metadata
    start = meta["visual_region_start_mm"]
    p = meta["pitch_mm"]
    depth = (meta["visual_bore_max_diameter_mm"] - meta["visual_bore_min_diameter_mm"]) / 2.0
    # Crest flat is first; the root flat follows crest + one flank.
    crest = inner_section_extents(nut.solid, start + (p / 4.0) / 2.0)
    root = inner_section_extents(nut.solid, start + p / 4.0 + 5.0 * p / 16.0 + p / 16.0)
    assert root is not None and crest is not None
    assert root["xlen"] == pytest.approx(meta["visual_bore_max_diameter_mm"], abs=0.01)
    assert crest["xlen"] == pytest.approx(meta["visual_bore_min_diameter_mm"], abs=0.01)
    assert depth > 0


def test_filled_and_translated_nuts_fail_validation(catalogue) -> None:
    from fastener_studio.geometry.hex_nut import HexNutGeometry
    import cadquery as cq

    resolved = nut_resolved(catalogue)
    nut = build_hex_nut(resolved)
    meta = dict(nut.metadata)
    filled = cq.Solid.makeCylinder(5.0, 5.0, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    assert not validate_hex_nut_geometry(HexNutGeometry(filled, meta), resolved)["ok"]
    translated = nut.solid.translate((1.0, 0, 0))
    assert not validate_hex_nut_geometry(HexNutGeometry(translated, meta), resolved)["ok"]


def test_short_visual_region_raises_structured_error(catalogue) -> None:
    resolved = nut_resolved(catalogue)
    resolved = with_dimension(resolved, "nut_height", 1_000)
    with pytest.raises(VisualThreadRegionTooShort):
        build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))


def _internal_visual_metrics(solid, meta):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType

    start = meta["visual_region_start_mm"]
    end = meta["visual_region_end_mm"]
    root_r = meta["visual_bore_max_diameter_mm"] / 2.0
    crest_r = meta["visual_bore_min_diameter_mm"] / 2.0
    root_widths = []
    crest_widths = []
    root_starts = []
    flank_widths = []
    flank_angles = []
    zs = []
    for face in solid.Faces():
        box = face.BoundingBox()
        if box.zmin < start - 0.01 or box.zmax > end + 0.01:
            continue
        adaptor = BRepAdaptor_Surface(face.wrapped)
        kind = adaptor.GetType()
        if kind == GeomAbs_SurfaceType.GeomAbs_Cylinder:
            radius = adaptor.Cylinder().Radius()
            if abs(radius - root_r) < 0.01:
                root_widths.append(box.zlen)
                root_starts.append(box.zmin)
                zs.extend([box.zmin, box.zmax])
            elif abs(radius - crest_r) < 0.01:
                crest_widths.append(box.zlen)
                zs.extend([box.zmin, box.zmax])
        elif kind == GeomAbs_SurfaceType.GeomAbs_Cone:
            radius = adaptor.Cone().RefRadius()
            if crest_r - 0.01 <= radius <= root_r + 0.01:
                flank_widths.append(box.zlen)
                flank_angles.append(2.0 * (90.0 - abs(math.degrees(adaptor.Cone().SemiAngle()))))
                zs.extend([box.zmin, box.zmax])
    root_starts.sort()
    pitches = [b - a for a, b in zip(root_starts, root_starts[1:])]
    return {
        "crest_diameter_mm": 2.0 * crest_r,
        "root_diameter_mm": 2.0 * root_r,
        "pitch_mm": pitches[0] if pitches else 0.0,
        "root_widths_mm": sorted(root_widths),
        "crest_widths_mm": sorted(crest_widths),
        "flank_widths_mm": sorted(flank_widths),
        "flank_angle_deg": sum(flank_angles) / len(flank_angles),
        "region_start_mm": min(zs),
        "region_end_mm": max(zs),
        "complete_periods": len([w for w in root_widths if abs(w - meta["pitch_mm"] / 8.0) < 0.01]),
        "tail_mm": max(crest_widths) if crest_widths else 0.0,
    }


@pytest.mark.parametrize(
    ("diameter", "pitch", "geometry"),
    [("6", "1.0", "hex"), ("6", "1.0", "thin_hex"), ("10", "1.5", "hex"), ("10", "1.25", "hex")],
)
def test_actual_internal_visual_profile_geometry(catalogue, diameter, pitch, geometry) -> None:
    import math

    resolved = nut_resolved(catalogue, diameter, pitch, geometry)
    nut = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    meta = nut.metadata
    m = _internal_visual_metrics(nut.solid, meta)
    depth = (meta["visual_bore_max_diameter_mm"] - meta["visual_bore_min_diameter_mm"]) / 2.0
    assert m["root_diameter_mm"] == pytest.approx(meta["visual_bore_max_diameter_mm"], abs=0.01)
    assert m["crest_diameter_mm"] == pytest.approx(meta["visual_bore_min_diameter_mm"], abs=0.01)
    assert m["pitch_mm"] == pytest.approx(float(pitch), abs=0.01)
    expected_crest = float(pitch) / 4.0
    expected_root = float(pitch) / 8.0
    expected_flank = 5.0 * float(pitch) / 16.0
    assert len([w for w in m["crest_widths_mm"] if abs(w - expected_crest) < 0.01]) >= meta["visual_groove_count"]
    assert len([w for w in m["root_widths_mm"] if abs(w - expected_root) < 0.01]) >= meta["visual_groove_count"]
    assert all(abs(w - expected_flank) < 0.01 for w in m["flank_widths_mm"])
    assert m["flank_angle_deg"] == pytest.approx(60.0, abs=0.2)
    assert m["region_start_mm"] == pytest.approx(meta["visual_region_start_mm"], abs=0.01)
    assert m["region_end_mm"] == pytest.approx(meta["visual_region_end_mm"], abs=0.01)
    assert m["complete_periods"] == meta["visual_groove_count"]
    assert depth > 0


def test_visual_profile_survives_step_round_trip(catalogue, tmp_path: Path) -> None:
    from fastener_studio.export.step import export_step, import_step
    from fastener_studio.geometry.hex_nut import HexNutGeometry

    resolved = nut_resolved(catalogue)
    nut = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    before = _internal_visual_metrics(nut.solid, nut.metadata)
    path = tmp_path / "visual-nut.step"
    export_step(nut.solid, path)
    imported = import_step(path)
    after = _internal_visual_metrics(imported, nut.metadata)
    for key in ("crest_diameter_mm", "root_diameter_mm", "pitch_mm", "flank_angle_deg", "region_start_mm", "region_end_mm"):
        assert after[key] == pytest.approx(before[key], abs=0.01)
    assert after["complete_periods"] == before["complete_periods"]
    assert validate_hex_nut_geometry(HexNutGeometry(imported, nut.metadata), resolved)["ok"]


def test_external_and_bore_entrance_chamfer_sections(catalogue) -> None:
    cases = [("4", "0.7", "hex"), ("6", "1.0", "hex"), ("6", "1.0", "thin_hex"), ("10", "1.5", "hex"), ("10", "1.5", "thin_hex")]
    for diameter, pitch, geometry in cases:
        resolved = nut_resolved(catalogue, diameter, pitch, geometry)
        nut = build_hex_nut(resolved)
        meta = nut.metadata
        m = meta["nut_height_mm"]; s = meta["width_across_flats_mm"]; e = meta["ideal_corner_diameter_mm"]
        ur = meta["nut_top_chamfer_radial_mm"]; uz = meta["nut_top_chamfer_axial_mm"]
        lr = meta["nut_bottom_chamfer_radial_mm"]; lz = meta["nut_bottom_chamfer_axial_mm"]
        top = slice_extents(nut.solid, m - uz / 2.0)
        bottom = slice_extents(nut.solid, lz / 2.0)
        assert top is not None and bottom is not None
        assert top["xlen"] == pytest.approx(s, abs=0.01)
        assert top["ylen"] < e
        assert bottom["xlen"] == pytest.approx(s, abs=0.01)
        assert bottom["ylen"] < e
        # Bore openings and the straight-bore transition must be present.
        upper = inner_section_extents(nut.solid, m - 0.01)
        lower = inner_section_extents(nut.solid, 0.01)
        assert upper is not None and lower is not None
        upper_expected = meta["bore_upper_entrance_diameter_mm"] - (
            meta["bore_upper_entrance_diameter_mm"] - meta["basic_internal_minor_diameter_mm"]
        ) * 0.01 / meta["bore_upper_entrance_depth_mm"]
        lower_expected = meta["bore_lower_entrance_diameter_mm"] - (
            meta["bore_lower_entrance_diameter_mm"] - meta["basic_internal_minor_diameter_mm"]
        ) * 0.01 / meta["bore_lower_entrance_depth_mm"]
        assert upper["xlen"] == pytest.approx(upper_expected, abs=0.01)
        assert lower["xlen"] == pytest.approx(lower_expected, abs=0.01)
        base_upper = inner_section_extents(nut.solid, m - meta["bore_upper_entrance_depth_mm"] - 0.01)
        base_lower = inner_section_extents(nut.solid, meta["bore_lower_entrance_depth_mm"] + 0.01)
        assert base_upper is not None and base_lower is not None
        assert base_upper["xlen"] == pytest.approx(meta["basic_internal_minor_diameter_mm"], abs=0.03)
        assert base_lower["xlen"] == pytest.approx(meta["basic_internal_minor_diameter_mm"], abs=0.03)


def test_malformed_nut_geometries_are_rejected(catalogue) -> None:
    import cadquery as cq
    from fastener_studio.geometry.hex_nut import HexNutGeometry

    resolved = nut_resolved(catalogue)
    nut = build_hex_nut(resolved)
    meta = dict(nut.metadata)
    s = meta["width_across_flats_mm"]; m = meta["nut_height_mm"]; d = meta["nominal_major_diameter_mm"]
    radius = s / math.sqrt(3.0)
    points = [
        (radius * math.cos(math.radians(30 + 60 * i)), radius * math.sin(math.radians(30 + 60 * i)))
        for i in range(6)
    ]
    prism = cq.Workplane("XY").polyline(points).close().extrude(m).val()

    eccentric = prism.cut(cq.Solid.makeCylinder(d / 2.0, m + 0.2, cq.Vector(0.8, 0, -0.1), cq.Vector(0, 0, 1)))
    assert not validate_hex_nut_geometry(HexNutGeometry(eccentric, meta), resolved)["ok"]

    blind = prism.cut(cq.Solid.makeCylinder(d / 2.0, m / 2.0 + 0.1, cq.Vector(0, 0, -0.1), cq.Vector(0, 0, 1)))
    assert not validate_hex_nut_geometry(HexNutGeometry(blind, meta), resolved)["ok"]

    rotated = nut.solid.rotate((0, 0, 0), (0, 0, 1), 30.0)
    assert not validate_hex_nut_geometry(HexNutGeometry(rotated, meta), resolved)["ok"]


def test_incorrect_visual_metadata_and_missing_profile_are_rejected(catalogue) -> None:
    from fastener_studio.geometry.hex_nut import HexNutGeometry

    resolved = nut_resolved(catalogue)
    visual = build_hex_nut(resolved, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL))
    wrong = dict(visual.metadata)
    wrong["visual_groove_pitch_mm"] = 1.25
    assert not validate_hex_nut_geometry(HexNutGeometry(visual.solid, wrong), resolved)["ok"]

    simplified = build_hex_nut(resolved)
    fake_visual = dict(simplified.metadata)
    fake_visual["thread_representation"] = "visual"
    fake_visual["visual_bore_max_diameter_mm"] = 6.0
    fake_visual["visual_bore_min_diameter_mm"] = 4.7876
    fake_visual["visual_region_start_mm"] = 0.3
    fake_visual["visual_region_end_mm"] = 4.7
    assert not validate_hex_nut_geometry(HexNutGeometry(simplified.solid, fake_visual), resolved)["ok"]
