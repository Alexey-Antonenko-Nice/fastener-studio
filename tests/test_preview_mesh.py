"""CAD-kernel tests for the preview mesh foundation."""

from __future__ import annotations

import struct
from pathlib import Path

import cadquery as cq
import pytest

from fastener_studio.cad.tessellation import HEADER, MAGIC, build_preview
from fastener_studio.export.step import export_step, import_step

pytestmark = pytest.mark.cad


def _step(tmp_path: Path, workplane) -> Path:
    path = tmp_path / "preview-source.step"
    export_step(workplane.val(), path)
    return path


def test_box_preview_is_watertight_oriented_and_scale_preserving(tmp_path: Path) -> None:
    path = _step(tmp_path, cq.Workplane("XY").box(10, 8, 6))
    solid = import_step(path)
    payload, metadata = build_preview(
        path, source_sha256="a" * 64, source_bytes=path.stat().st_size,
        linear=0.02, angular=0.2, crease=35,
    )
    magic, version, flags, vertices, triangles = struct.unpack_from("<4sHHII", payload)
    assert (magic, version, vertices, triangles) == (MAGIC, 1, metadata["vertex_count"], metadata["triangle_count"])
    assert metadata["validation"]["ok"]
    assert metadata["validation"]["boundary_edge_count"] == 0
    assert metadata["validation"]["nonmanifold_edge_count"] == 0
    assert abs(metadata["mesh_volume_mm3"] - solid.Volume()) / solid.Volume() < 0.02
    assert metadata["bbox_mm"] == pytest.approx(metadata["shape_bbox_mm"], abs=0.05)
    assert metadata["vertex_count"] > 0 and metadata["triangle_count"] > 0
    # A box has six planar normal directions; crease splitting must not blur them.
    _, _, _, nv, _ = struct.unpack_from("<4sHHII", payload)
    offset = HEADER.size + nv * 12
    normals = {tuple(round(v, 3) for v in struct.unpack_from("<3f", payload, offset + i * 12)) for i in range(nv)}
    assert normals == {(-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0),
                       (0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (0.0, 0.0, 1.0)}


def test_cylinder_has_smooth_varying_normals_not_all_identical(tmp_path: Path) -> None:
    path = _step(tmp_path, cq.Workplane("XY").circle(5).extrude(20))
    payload, metadata = build_preview(
        path, source_sha256="b" * 64, source_bytes=path.stat().st_size,
        linear=0.02, angular=0.2, crease=35,
    )
    assert metadata["validation"]["ok"]
    # Parse the normal array and assert it is finite and not a single flat normal.
    _, _, _, nv, _ = struct.unpack_from("<4sHHII", payload)
    offset = HEADER.size + nv * 12
    normals = [struct.unpack_from("<3f", payload, offset + i * 12) for i in range(nv)]
    assert len({tuple(round(v, 4) for v in normal) for normal in normals}) > 8
    assert all(abs((n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5 - 1.0) < 1e-4 for n in normals)
