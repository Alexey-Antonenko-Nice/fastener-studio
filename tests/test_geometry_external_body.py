"""Focused tests for the extracted external body and reusable body validation."""

from __future__ import annotations

import math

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
from fastener_studio.geometry.external_body import UNION_OVERLAP_MM, build_external_body
from fastener_studio.geometry.hex_head import build_hex_head_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.validation import slice_extents, validate_external_body
from support.domain_fixtures import FIXTURE_DIR

pytestmark = pytest.mark.cad

MM = parse_length_um


def test_external_body_builds_a_full_cylinder_without_head_dimensions() -> None:
    body = build_external_body(
        diameter_mm=6.0,
        length_mm=20.0,
        threaded_length_mm=20.0,
        shank_diameter_mm=None,
        partial=False,
        transition_radius_mm=None,
        bearing_face_diameter_mm=None,
        bearing_face_height_mm=None,
        end_chamfer_length_mm=None,
        end_chamfer_angle_deg=None,
        radial_envelope_mm=3.2,
        visual_plan=None,
    ).val()
    box = body.BoundingBox()
    assert body.isValid()
    assert len(body.Solids()) == 1
    assert box.zmin == pytest.approx(-20.0, abs=1e-6)
    assert box.zmax == pytest.approx(UNION_OVERLAP_MM, abs=1e-6)
    assert box.xlen == pytest.approx(6.0, abs=1e-6)
    assert body.Volume() == pytest.approx(math.pi * 3.0**2 * 20.0, rel=1e-4)


def test_external_body_builds_partial_shank_transition_and_end_chamfer() -> None:
    body = build_external_body(
        diameter_mm=6.0,
        length_mm=30.0,
        threaded_length_mm=15.0,
        shank_diameter_mm=5.5,
        partial=True,
        transition_radius_mm=0.25,
        bearing_face_diameter_mm=None,
        bearing_face_height_mm=None,
        end_chamfer_length_mm=0.8,
        end_chamfer_angle_deg=40.0,
        radial_envelope_mm=4.35,
        visual_plan=None,
    ).val()
    assert body.isValid()
    assert len(body.Solids()) == 1
    box = body.BoundingBox()
    assert box.zmin == pytest.approx(-30.0, abs=1e-6)
    assert box.zmax == pytest.approx(UNION_OVERLAP_MM, abs=1e-6)
    shank = slice_extents(body, -10.0)
    assert shank is not None
    assert shank["xlen"] == pytest.approx(5.5, abs=5e-3)
    tip = slice_extents(body, -29.6)
    assert tip is not None
    assert tip["xlen"] < 6.0


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(FIXTURE_DIR)


@pytest.mark.parametrize(
    "representation",
    [ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL],
)
def test_external_body_validation_accepts_generated_hex_body(catalogue, representation) -> None:
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.HEX,
            drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6.0"),
            pitch_um=MM("1.0"),
            length_um=MM("30"),
            thread_coverage=ThreadCoverage("partial"),
            standard_preference=StandardPreference("SYNTH", "9060"),
        ),
    )
    geometry = build_hex_head_fastener(
        resolved, GeometryOptions(thread_representation=representation)
    )
    assert validate_external_body(geometry.solid, geometry.metadata) == []
