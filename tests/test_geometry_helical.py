"""Real-kernel tests for the reusable external helical generator."""
from __future__ import annotations

from pathlib import Path

import pytest

from fastener_studio.export.step import compare_shapes, export_step, import_step
from fastener_studio.geometry.helical import (
    ConstructionStrategy,
    HelicalConstructionError,
    HelicalThreadParameters,
    build_helical_thread,
)

pytestmark = pytest.mark.cad


def _build(d: float, p: float, length: float, strategy: ConstructionStrategy):
    return build_helical_thread(
        HelicalThreadParameters(d, p, length, strategy=strategy)
    )


def _assert_contract(result, *, length: float, reference: float = 0.0) -> None:
    solid = result.solid
    diag = result.diagnostics
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    assert len(solid.Shells()) == 1
    box = solid.BoundingBox()
    assert box.zmin == pytest.approx(reference - length, abs=2e-3)
    assert box.zmax == pytest.approx(reference, abs=2e-3)
    assert box.xlen == pytest.approx(diag.profile.nominal_diameter_mm, abs=2e-3)
    assert solid.Volume() > 0
    assert diag.volume_mm3 == pytest.approx(solid.Volume())
    relative = abs(diag.volume_mm3 - diag.profile.expected_volume_mm3) / (
        diag.profile.expected_volume_mm3
    )
    assert relative <= 0.02


def test_refined_d_m6_reference():
    result = _build(6.0, 1.0, 20.0, ConstructionStrategy.REFINED_D)
    _assert_contract(result, length=20.0)
    assert result.diagnostics.block_count is None
    assert result.diagnostics.free_edge_count == 0
    assert result.diagnostics.stage == "complete"


def test_refined_d_small_diameter_reference():
    result = _build(3.0, 0.5, 6.0, ConstructionStrategy.REFINED_D)
    _assert_contract(result, length=6.0)


def test_refined_d_fractional_lengths():
    for length in (5.25, 5.75):
        result = _build(6.0, 1.0, length, ConstructionStrategy.REFINED_D)
        _assert_contract(result, length=length)


def test_axial_reference_shift():
    result = build_helical_thread(
        HelicalThreadParameters(
            3.0, 0.5, 6.0, axial_reference_mm=10.0,
            strategy=ConstructionStrategy.REFINED_D,
        )
    )
    _assert_contract(result, length=6.0, reference=10.0)


def test_e5_m6_reference_and_physical_blocks():
    result = _build(6.0, 1.0, 20.0, ConstructionStrategy.E5)
    _assert_contract(result, length=20.0)
    assert result.diagnostics.block_count == 4


def test_e5_m10_fine_pitch_reference():
    result = _build(10.0, 1.0, 30.0, ConstructionStrategy.E5)
    _assert_contract(result, length=30.0)
    assert result.diagnostics.block_count == 6


def test_e5_m16_physical_block_count():
    result = _build(16.0, 2.0, 50.0, ConstructionStrategy.E5)
    _assert_contract(result, length=50.0)
    assert result.diagnostics.block_count == 5


def test_e5_fractional_m6_and_m10():
    for d, p, length in ((6.0, 1.0, 5.25), (6.0, 1.0, 12.5), (10.0, 1.0, 25.25)):
        result = _build(d, p, length, ConstructionStrategy.E5)
        _assert_contract(result, length=length)


def test_e5_fractional_m16_51_remainder_terminal():
    result = _build(16.0, 2.0, 51.0, ConstructionStrategy.E5)
    _assert_contract(result, length=51.0)
    assert result.diagnostics.block_count == 6


def test_m16_core_offset_eliminates_preview_topology_defect(tmp_path: Path):
    result = _build(16.0, 2.0, 50.0, ConstructionStrategy.E5)
    assert result.diagnostics.construction.root_core_offset_mm == 0.002
    path = tmp_path / "M16_P2_L50_corrected.step"
    export_step(result.solid, path)
    reimported = import_step(path)
    assert reimported.isValid()
    assert len(reimported.Solids()) == 1

    from fastener_studio.cad.tessellation import build_preview
    from fastener_studio.cad import protocol
    from fastener_studio.export.step import sha256_file

    payload, metadata = build_preview(
        path,
        source_sha256=sha256_file(path),
        source_bytes=path.stat().st_size,
        linear=protocol.PREVIEW_LINEAR_DEFLECTION_MM,
        angular=protocol.PREVIEW_ANGULAR_DEFLECTION_RAD,
        crease=protocol.PREVIEW_CREASE_ANGLE_DEG,
    )
    assert len(payload) > 0
    assert metadata["validation"]["nonmanifold_edge_count"] == 0


def test_e5_fractional_m16_40_5_partial_remainder():
    result = _build(16.0, 2.0, 40.5, ConstructionStrategy.E5)
    _assert_contract(result, length=40.5)
    assert result.diagnostics.block_count == 5


def test_small_pitch_validated_directions():
    # These are diagnostics, not a claim of arbitrary small-pitch support.
    d1 = _build(1.0, 0.25, 3.0, ConstructionStrategy.REFINED_D)
    _assert_contract(d1, length=3.0)
    e5 = _build(2.0, 0.4, 5.0, ConstructionStrategy.E5)
    _assert_contract(e5, length=5.0)
    e5_small = _build(1.0, 0.25, 3.0, ConstructionStrategy.E5)
    _assert_contract(e5_small, length=3.0)


def test_known_small_pitch_strategy_failures_are_structured():
    with pytest.raises(HelicalConstructionError) as direct_error:
        _build(2.0, 0.4, 5.0, ConstructionStrategy.REFINED_D)
    assert direct_error.value.details.get("stage") in {"sewing", "surface"}
    # E5 succeeds in the same small-pitch diagnostic; this is recorded as a
    # strategy-specific result, not a universal scaling rule.


def test_step_round_trip(tmp_path: Path):
    result = _build(6.0, 1.0, 20.0, ConstructionStrategy.REFINED_D)
    path = tmp_path / "M6x20-D.step"
    export_step(result.solid, path)
    reimported = import_step(path)
    comparison = compare_shapes(
        result.solid,
        reimported,
        bounding_tolerance_mm=1e-3,
        volume_relative_tolerance=1e-5,
    )
    assert comparison["ok"], comparison["differences"]
    assert len(reimported.Solids()) == 1
    assert reimported.isValid()
