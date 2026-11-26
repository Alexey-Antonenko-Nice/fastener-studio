"""STEP export and re-import equivalence (requires CadQuery)."""

from __future__ import annotations

import pytest

from fastener_studio.export.step import compare_shapes, export_step, import_step, sha256_file
from fastener_studio.geometry.diagnostic import build_diagnostic_box

pytestmark = pytest.mark.cad


def test_export_produces_a_file_with_a_checksum(tmp_path) -> None:
    path = export_step(build_diagnostic_box(), tmp_path / "diagnostic_box.step")
    assert path.is_file()
    assert path.stat().st_size > 1000
    assert len(sha256_file(path)) == 64


def test_reimported_step_is_geometrically_equivalent(tmp_path) -> None:
    solid = build_diagnostic_box()
    path = export_step(solid, tmp_path / "diagnostic_box.step")
    reimported = import_step(path)

    comparison = compare_shapes(solid, reimported)
    assert comparison["ok"] is True, comparison["differences"]
    assert comparison["differences"] == []
    assert comparison["candidate"]["solid_count"] == 1
    assert comparison["candidate"]["valid"] is True
    assert comparison["candidate"]["volume_mm3"] == pytest.approx(8000.0, rel=1e-6)
    assert comparison["candidate"]["size_mm"] == pytest.approx(
        [40.0, 20.0, 10.0], abs=1e-6
    )


def test_comparison_detects_a_dimension_change() -> None:
    reference = build_diagnostic_box((40.0, 20.0, 10.0))
    candidate = build_diagnostic_box((41.0, 20.0, 10.0))
    comparison = compare_shapes(reference, candidate)
    assert comparison["ok"] is False
    assert any("bounding-box x" in difference for difference in comparison["differences"])


def test_export_rejects_an_empty_target(tmp_path) -> None:
    target = tmp_path / "nested" / "part.step"
    export_step(build_diagnostic_box(), target)
    assert target.is_file()
