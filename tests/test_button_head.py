"""Synthetic rounded button-head socket screw tests."""

from __future__ import annotations

import dataclasses
import hashlib
from pathlib import Path

import pytest

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    ThreadCoverage,
)
from fastener_studio.domain.errors import ResolutionError
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.cad.cache import cache_identity
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import export_step, import_step
from fastener_studio.geometry.button_head import build_button_head_fastener
from fastener_studio.geometry.errors import InconsistentGeometryDimension, UnsupportedComponentGeometry
from fastener_studio.geometry.generation import generate_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad


def catalogue():
    return load_catalogue(FIXTURE_DIR)


MM = parse_length_um


def selection(diameter="6", pitch="1", length="20", coverage=ThreadCoverage.FULL):
    return HeadedSelection(
        head=HeadGeometry.BUTTON,
        drive=DriveType.INTERNAL_HEX,
        diameter_um=MM(diameter),
        pitch_um=MM(pitch),
        length_um=MM(length),
        thread_coverage=coverage,
        standard_preference=StandardPreference("SYNTH", "9095"),
    )


def resolved(diameter="6", pitch="1", length="20", coverage=ThreadCoverage.FULL):
    return resolve(catalogue(), selection(diameter, pitch, length, coverage))


def generated(diameter="6", pitch="1", length="20", rep=ThreadRepresentation.SIMPLIFIED, coverage=ThreadCoverage.FULL):
    return generate_fastener(
        resolved(diameter, pitch, length, coverage),
        GeometryOptions(thread_representation=rep),
        GenerationPolicy.DEVELOPMENT,
    )


def dimension(resolved_fastener, key, value_um):
    values = dict(resolved_fastener.dimensions)
    values[key] = dataclasses.replace(values[key], value_um=value_um, value_mdeg=None)
    return dataclasses.replace(resolved_fastener, dimensions=values)


def test_button_fixture_loads_as_synthetic_headed_variant():
    cat = catalogue()
    dataset = next(d for d in cat if d.standard.number == "9095")
    assert dataset.dataset_id == "synth-button-9095"
    assert dataset.variants[0].head == "button"
    assert dataset.variants[0].drive == "internal_hex"
    assert dataset.production_supported is False
    assert len(dataset.sizes) == 7
    assert all("button_rim_height" in s.dimensions for s in dataset.sizes)
    assert all("head_top_plateau_diameter" in s.dimensions for s in dataset.sizes)


def test_button_generation_simplified_and_visual_one_valid_solid():
    for rep in (ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL):
        result = generated(rep=rep)
        box = result.solid.BoundingBox()
        assert len(result.solid.Solids()) == 1
        assert result.solid.isValid()
        assert result.solid.Volume() > 0
        assert box.zmin == pytest.approx(-20.0)
        assert box.zmax == pytest.approx(3.5)
        assert box.xlen == pytest.approx(10.5)
        assert result.metadata["button_rim_height_mm"] == pytest.approx(0.5)
        assert result.metadata["head_top_plateau_diameter_mm"] == pytest.approx(6.2)
        assert result.metadata["minimum_remaining_wall_mm"] > 0
        assert result.metadata["socket_remaining_material_below_mm"] > 0
        assert result.metadata["actual_thread_representation"] == rep.value


def test_button_sizes_and_partial_coverage_generate():
    specs = (
        ("3", "0.5", "8"),
        ("4", "0.7", "10"),
        ("5", "0.8", "12"),
        ("6", "1", "20"),
        ("8", "1.25", "20"),
        ("10", "1.5", "25"),
        ("12", "1.75", "30"),
    )
    for diameter, pitch, length in specs:
        result = generated(diameter, pitch, length)
        assert result.solid.isValid()
        assert len(result.solid.Solids()) == 1
        assert result.metadata["head_diameter_mm"] > 0
        assert result.metadata["head_height_mm"] > 0
        assert result.metadata["crown_face_count"] == 1
        assert result.metadata["crown_surface_types"] == ["REVOLUTION"]
    partial = generated("6", "1", "30", rep=ThreadRepresentation.VISUAL, coverage=ThreadCoverage.PARTIAL)
    assert partial.metadata["threaded_length_mm"] == 20
    assert partial.metadata["thread_coverage"] == "partial"
    assert partial.solid.isValid()


def test_button_actual_dimensions_and_profile_are_measured():
    result = generated()
    metadata = result.metadata
    assert metadata["head_diameter_mm"] == pytest.approx(10.5)
    assert metadata["head_height_mm"] == pytest.approx(3.5)
    assert metadata["button_rim_height_mm"] == pytest.approx(0.5)
    assert metadata["head_top_plateau_diameter_mm"] == pytest.approx(6.2)
    assert metadata["socket_width_across_flats_mm"] == pytest.approx(4.0)
    assert metadata["socket_width_across_corners_mm"] == pytest.approx(4.6188021535)
    assert metadata["socket_depth_mm"] == pytest.approx(2.4)
    assert metadata["socket_bottom_z_mm"] == pytest.approx(1.1)
    assert metadata["head_profile"].startswith("cylindrical_rim_plus_exact_quarter_ellipse")
    assert metadata["crown_face_count"] == 1
    assert metadata["crown_surface_types"] == ["REVOLUTION"]
    assert metadata["crown_tangency"] == "vertical_at_rim_horizontal_at_plateau"
    assert metadata["head_profile_face_count_before_boolean"] == 4
    assert metadata["head_profile_surface_types_before_boolean"] == ["CYLINDER", "PLANE", "PLANE", "REVOLUTION"]


def test_invalid_button_profiles_are_rejected_with_structured_errors():
    base = resolved()
    with pytest.raises(InconsistentGeometryDimension):
        build_button_head_fastener(dimension(base, "drive_recess_depth", MM("4.0")), GeometryOptions())
    with pytest.raises(InconsistentGeometryDimension):
        build_button_head_fastener(dimension(base, "head_top_plateau_diameter", MM("4.0")), GeometryOptions())
    with pytest.raises(InconsistentGeometryDimension):
        build_button_head_fastener(dimension(base, "button_rim_height", MM("4.0")), GeometryOptions())
    with pytest.raises(InconsistentGeometryDimension):
        build_button_head_fastener(dimension(base, "head_height", 0), GeometryOptions())


def test_button_is_exposed_in_development_and_excluded_from_production():
    cat = catalogue()
    from fastener_studio.api.catalogue_service import catalogue_payload

    development = catalogue_payload(cat, development=True)
    assert any(family.get("head") == "button" for family in development["families"])
    assert any(standard.get("dataset_id") == "synth-button-9095" for standard in development["standards"])
    production = catalogue_payload(cat, development=False)
    assert production["empty"] is True
    with pytest.raises(ResolutionError):
        resolve(cat, dataclasses.replace(selection(), standard_preference=StandardPreference("SYNTH", "9999")))


def test_button_step_round_trip(tmp_path: Path):
    result = generated(rep=ThreadRepresentation.SIMPLIFIED)
    target = tmp_path / "button.step"
    export_step(result.solid, target)
    reimported = import_step(target)
    assert len(reimported.Solids()) == 1
    assert reimported.isValid()
    assert reimported.Volume() == pytest.approx(result.solid.Volume(), rel=1e-6)
    assert hashlib.sha256(target.read_bytes()).hexdigest()


def test_existing_cylindrical_socket_head_is_unchanged():
    cat = catalogue()
    cylindrical = HeadedSelection(
        head=HeadGeometry.CYLINDRICAL,
        drive=DriveType.INTERNAL_HEX,
        diameter_um=MM("6"),
        pitch_um=MM("1"),
        length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9070"),
    )
    result = generate_fastener(
        resolve(cat, cylindrical),
        GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),
        GenerationPolicy.DEVELOPMENT,
    )
    assert result.metadata["generator"] == "socket_head_fastener"
    assert len(result.solid.Solids()) == 1
    assert result.solid.isValid()
    assert result.solid.Volume() == pytest.approx(865.074, rel=1e-5)
    assert result.solid.BoundingBox().xlen == pytest.approx(10.0)


def test_button_cache_identity_is_independent_of_socket_head():
    cat = catalogue()
    button = generate_fastener(
        resolved(), GeometryOptions(thread_representation=ThreadRepresentation.SIMPLIFIED), GenerationPolicy.DEVELOPMENT
    )
    cylindrical = resolve(
        cat,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )
    assert button.metadata["dataset_id"] == "synth-button-9095"
    assert cache_identity(resolved(), {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT)[0] != cache_identity(cylindrical, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT)[0]
