"""Synthetic integral-collar flanged button-head tests."""

from __future__ import annotations

import dataclasses
import hashlib
from pathlib import Path

import pytest

from fastener_studio.cad.cache import cache_identity
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadGeometry,
    HeadedSelection,
    ThreadCoverage,
)
from fastener_studio.domain.errors import ResolutionError
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import export_step, import_step
from fastener_studio.geometry.errors import InconsistentGeometryDimension
from fastener_studio.geometry.generation import generate_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import slice_extents
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad
MM = parse_length_um


def catalogue():
    return load_catalogue(FIXTURE_DIR)


def selection(diameter="6", pitch="1", length="20", coverage=ThreadCoverage.FULL):
    return HeadedSelection(
        head=HeadGeometry.FLANGED_BUTTON,
        drive=DriveType.INTERNAL_HEX,
        diameter_um=MM(diameter),
        pitch_um=MM(pitch),
        length_um=MM(length),
        thread_coverage=coverage,
        standard_preference=StandardPreference("SYNTH", "9096"),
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


def test_flanged_button_fixture_and_required_dimensions():
    cat = catalogue()
    dataset = next(d for d in cat if d.standard.number == "9096")
    assert dataset.dataset_id == "synth-flanged-button-9096"
    assert dataset.variants[0].head == "flanged_button"
    assert dataset.production_supported is False
    assert len(dataset.sizes) == 7
    for size in dataset.sizes:
        for key in ("head_diameter", "head_height", "flange_diameter", "flange_thickness", "button_rim_height", "head_top_plateau_diameter"):
            assert key in size.dimensions


def test_flanged_button_all_sizes_generate_with_integral_collar():
    specs = (
        ("3", "0.5", "8", 8.0, 1.65),
        ("4", "0.7", "10", 10.5, 2.2),
        ("5", "0.8", "12", 12.8, 2.75),
        ("6", "1", "20", 14.5, 3.3),
        ("8", "1.25", "20", 18.5, 4.4),
        ("10", "1.5", "25", 23.0, 5.5),
        ("12", "1.75", "30", 27.5, 6.6),
    )
    for diameter, pitch, length, flange_diameter, head_height in specs:
        result = generated(diameter, pitch, length)
        box = result.solid.BoundingBox()
        assert len(result.solid.Solids()) == 1
        assert result.solid.isValid()
        assert box.xlen == pytest.approx(flange_diameter)
        assert result.metadata["head_height_mm"] == pytest.approx(head_height)
        assert box.zmax == pytest.approx(head_height)
        assert result.metadata["flange_is_integral"] is True
        assert result.metadata["crown_face_count"] == 1
        assert result.metadata["crown_surface_types"] == ["REVOLUTION"]
        assert result.metadata["head_profile_face_count_before_boolean"] == 6
        assert result.metadata["minimum_remaining_wall_mm"] > 0
        assert result.metadata["socket_bottom_z_mm"] > 0
        assert result.metadata["socket_extends_into_collar"] is (result.metadata["socket_bottom_z_mm"] < result.metadata["flange_thickness_mm"])


def test_flanged_button_actual_collar_head_and_socket_dimensions():
    result = generated()
    metadata = result.metadata
    assert metadata["head_diameter_mm"] == pytest.approx(10.5)
    assert metadata["head_height_mm"] == pytest.approx(3.3)
    assert metadata["flange_diameter_mm"] == pytest.approx(14.5)
    assert metadata["flange_thickness_mm"] == pytest.approx(1.2)
    assert metadata["crown_start_z_mm"] == pytest.approx(1.7)
    assert metadata["socket_width_across_flats_mm"] == pytest.approx(4.0)
    assert metadata["socket_depth_mm"] == pytest.approx(2.4)
    assert metadata["socket_bottom_z_mm"] == pytest.approx(0.9)
    assert metadata["socket_extends_into_collar"] is True
    assert metadata["minimum_remaining_wall_mm"] == pytest.approx(0.6)
    collar = slice_extents(result.solid, 0.6)
    assert collar is not None
    assert collar["xlen"] == pytest.approx(14.5, abs=5e-3)
    head = slice_extents(result.solid, 1.7 + 0.25 * (3.3 - 1.7))
    assert head is not None
    assert head["xlen"] < 14.5


def test_flanged_button_visual_and_partial_threads():
    visual = generated(rep=ThreadRepresentation.VISUAL)
    assert visual.metadata["actual_thread_representation"] == "visual"
    assert visual.metadata["crown_face_count"] == 1
    partial = generated("6", "1", "35", rep=ThreadRepresentation.VISUAL, coverage=ThreadCoverage.PARTIAL)
    assert partial.metadata["threaded_length_mm"] == pytest.approx(25)
    assert partial.metadata["thread_coverage"] == "partial"
    assert partial.solid.isValid()


def test_invalid_flanged_collar_socket_and_profile_are_rejected():
    base = resolved()
    with pytest.raises(InconsistentGeometryDimension):
        generate_fastener(dimension(base, "flange_diameter", MM("10.0")), GeometryOptions(), GenerationPolicy.DEVELOPMENT)
    with pytest.raises(InconsistentGeometryDimension):
        generate_fastener(dimension(base, "flange_thickness", MM("5.2")), GeometryOptions(), GenerationPolicy.DEVELOPMENT)
    with pytest.raises(InconsistentGeometryDimension):
        generate_fastener(dimension(base, "drive_recess_depth", MM("4.2")), GeometryOptions(), GenerationPolicy.DEVELOPMENT)
    with pytest.raises(InconsistentGeometryDimension):
        generate_fastener(dimension(base, "head_top_plateau_diameter", MM("4.0")), GeometryOptions(), GenerationPolicy.DEVELOPMENT)


def test_flanged_button_step_round_trip(tmp_path: Path):
    result = generated()
    target = tmp_path / "flanged-button.step"
    export_step(result.solid, target)
    reimported = import_step(target)
    assert len(reimported.Solids()) == 1
    assert reimported.isValid()
    assert reimported.Volume() == pytest.approx(result.solid.Volume(), rel=1e-6)
    assert len(reimported.Faces()) == len(result.solid.Faces())
    assert sum(1 for face in reimported.Faces() if face.geomType() == "REVOLUTION") == 1
    assert hashlib.sha256(target.read_bytes()).hexdigest()


def test_standard_button_and_socket_head_regression():
    cat = catalogue()
    standard = resolve(
        cat,
        HeadedSelection(
            head=HeadGeometry.BUTTON,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM("20"),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9095"),
        ),
    )
    simplified = generate_fastener(standard, GeometryOptions(), GenerationPolicy.DEVELOPMENT)
    visual = generate_fastener(standard, GeometryOptions(thread_representation=ThreadRepresentation.VISUAL), GenerationPolicy.DEVELOPMENT)
    assert simplified.solid.Volume() == pytest.approx(790.197, rel=1e-5)
    assert visual.solid.Volume() == pytest.approx(689.172, rel=1e-5)
    assert len(simplified.solid.Faces()) == 16
    assert len(simplified.solid.Edges()) == 33
    assert simplified.metadata["crown_face_count"] == 1


def test_flanged_button_public_exclusion_and_cache_identity():
    cat = catalogue()
    from fastener_studio.api.catalogue_service import catalogue_payload

    payload = catalogue_payload(cat, development=True)
    assert any(family.get("head") == "flanged_button" for family in payload["families"])
    assert any(standard.get("dataset_id") == "synth-flanged-button-9096" for standard in payload["standards"])
    assert catalogue_payload(cat, development=False)["empty"] is True
    with pytest.raises(ResolutionError):
        resolve(cat, dataclasses.replace(selection(), standard_preference=StandardPreference("SYNTH", "9999")))
    key = lambda fastener: cache_identity(
        fastener, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT
    )[0]
    assert key(resolved()) != key(
        resolve(
            cat,
            HeadedSelection(
                head=HeadGeometry.BUTTON,
                drive=DriveType.INTERNAL_HEX,
                diameter_um=MM("6"),
                pitch_um=MM("1"),
                length_um=MM("20"),
                thread_coverage=ThreadCoverage.FULL,
                standard_preference=StandardPreference("SYNTH", "9095"),
            ),
        )
    )
