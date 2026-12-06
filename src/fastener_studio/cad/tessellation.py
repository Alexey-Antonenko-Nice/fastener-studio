"""CAD-kernel tessellation for the browser preview foundation.

This module is imported only by the isolated CAD worker.  It converts a
validated, already-published STEP artifact into a compact indexed triangle mesh
with crease-aware vertex normals.  It never writes STEP or changes geometry.
"""

from __future__ import annotations

import math
import struct
import time
from collections import defaultdict
from typing import Any

from ..export.step import import_step
from . import protocol
from ..geometry.errors import InvalidGeometry

MAGIC = b"FSPV"
VERSION = 1
HEADER = struct.Struct("<4sHHII")
PREVIEW_FILENAME = "preview.bin"
AREA_EPSILON_MM2 = 1e-10
BBOX_TOLERANCE_MM = 0.05
VOLUME_RELATIVE_TOLERANCE = 0.02
NORMAL_UNIT_TOLERANCE = 1e-4


def _unit(vector: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(vector[0] * vector[0] + vector[1] * vector[1] + vector[2] * vector[2])
    if length <= 0 or not math.isfinite(length):
        return (0.0, 0.0, 0.0)
    return (vector[0] / length, vector[1] / length, vector[2] / length)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _triangle_data(positions, triangles):
    normals = []
    areas = []
    for a, b, c in triangles:
        pa, pb, pc = positions[a], positions[b], positions[c]
        normal = _cross(_sub(pb, pa), _sub(pc, pa))
        area = 0.5 * math.sqrt(_dot(normal, normal))
        normals.append(_unit(normal))
        areas.append(area)
    return normals, areas


def _crease_indices(positions, triangles, normals, areas, crease_angle_deg):
    """Duplicate vertices only where incident face normals exceed the crease angle."""

    cosine = math.cos(math.radians(crease_angle_deg))
    incident = defaultdict(list)
    for triangle_index, triangle in enumerate(triangles):
        for vertex_index in triangle:
            incident[vertex_index].append(triangle_index)

    output_positions = []
    output_normals = []
    output_indices = []
    index_cache: dict[tuple[int, int], int] = {}

    for triangle_index, triangle in enumerate(triangles):
        for corner, vertex_index in enumerate(triangle):
            incident_triangles = incident[vertex_index]
            # Union incident triangles whose normals are within the smooth angle.
            parent = {other: other for other in incident_triangles}

            def find(value):
                while parent[value] != value:
                    parent[value] = parent[parent[value]]
                    value = parent[value]
                return value

            def union(left, right):
                left_root, right_root = find(left), find(right)
                if left_root != right_root:
                    parent[right_root] = left_root

            for i, left in enumerate(incident_triangles):
                for right in incident_triangles[i + 1:]:
                    if _dot(normals[left], normals[right]) >= cosine:
                        union(left, right)

            root = find(triangle_index)
            key = (vertex_index, root)
            output_index = index_cache.get(key)
            if output_index is None:
                weighted = [0.0, 0.0, 0.0]
                for other in incident_triangles:
                    if find(other) != root:
                        continue
                    weight = areas[other]
                    normal = normals[other]
                    weighted[0] += normal[0] * weight
                    weighted[1] += normal[1] * weight
                    weighted[2] += normal[2] * weight
                normal = _unit(tuple(weighted))
                if normal == (0.0, 0.0, 0.0):
                    normal = normals[triangle_index]
                output_index = len(output_positions)
                index_cache[key] = output_index
                output_positions.append(positions[vertex_index])
                output_normals.append(normal)
            output_indices.append(output_index)
    return output_positions, output_normals, output_indices


def _bbox(positions):
    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    zs = [p[2] for p in positions]
    return [min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)]


def _signed_volume(positions, indices):
    volume = 0.0
    for i in range(0, len(indices), 3):
        a = positions[indices[i]]
        b = positions[indices[i + 1]]
        c = positions[indices[i + 2]]
        volume += _dot(a, _cross(b, c)) / 6.0
    return volume


def _weld_key(position):
    return (round(position[0], 6), round(position[1], 6), round(position[2], 6))


def _edge_validation(positions, indices):
    edges = defaultdict(lambda: [0, 0])  # count, orientation sum
    for i in range(0, len(indices), 3):
        triangle = indices[i:i + 3]
        for first, second in zip(triangle, (triangle[1], triangle[2], triangle[0])):
            a, b = _weld_key(positions[first]), _weld_key(positions[second])
            if a == b:
                continue
            key = (a, b) if a < b else (b, a)
            edges[key][0] += 1
            edges[key][1] += 1 if a < b else -1
    boundary = sum(1 for count, _ in edges.values() if count == 1)
    nonmanifold = sum(1 for count, _ in edges.values() if count > 2)
    inconsistent = sum(1 for count, orientation in edges.values() if count == 2 and orientation != 0)
    return boundary, nonmanifold, inconsistent


def _validate(
    positions,
    normals,
    indices,
    *,
    shape_bbox,
    shape_volume,
    crease_angle_deg,
):
    problems: list[str] = []
    if not positions or not indices:
        raise InvalidGeometry("Tessellation produced an empty mesh.", details={"kind": "preview"})
    finite_positions = all(math.isfinite(value) for position in positions for value in position)
    finite_normals = all(math.isfinite(value) for normal in normals for value in normal)
    if not finite_positions:
        problems.append("non-finite vertex coordinate")
    if not finite_normals:
        problems.append("non-finite vertex normal")
    if any(index < 0 or index >= len(positions) for index in indices):
        problems.append("triangle index out of range")
    unit_ok = all(abs(math.sqrt(_dot(normal, normal)) - 1.0) <= NORMAL_UNIT_TOLERANCE for normal in normals)
    if not unit_ok:
        problems.append("non-unit normal")

    degenerate = 0
    for i in range(0, len(indices), 3):
        pa, pb, pc = positions[indices[i]], positions[indices[i + 1]], positions[indices[i + 2]]
        cross = _cross(_sub(pb, pa), _sub(pc, pa))
        area = 0.5 * math.sqrt(_dot(cross, cross))
        if not math.isfinite(area) or area <= AREA_EPSILON_MM2:
            degenerate += 1
    if degenerate:
        problems.append(f"{degenerate} zero-area triangle(s)")

    boundary, nonmanifold, inconsistent = _edge_validation(positions, indices)
    if boundary:
        problems.append(f"{boundary} boundary edge(s)")
    if nonmanifold:
        problems.append(f"{nonmanifold} non-manifold edge(s)")
    if inconsistent:
        problems.append(f"{inconsistent} inconsistently wound edge(s)")

    mesh_volume = _signed_volume(positions, indices)
    if mesh_volume < 0:
        # Shape tessellation should be outward-facing.  Reversing is deterministic
        # and reported so callers never receive an inside-out mesh.
        for i in range(0, len(indices), 3):
            indices[i + 1], indices[i + 2] = indices[i + 2], indices[i + 1]
        normals[:] = [(-n[0], -n[1], -n[2]) for n in normals]
        mesh_volume = -mesh_volume
        problems.append("winding was inward; reversed deterministically")
    volume_relative = abs(mesh_volume - shape_volume) / shape_volume if shape_volume > 0 else 0.0
    if volume_relative > VOLUME_RELATIVE_TOLERANCE:
        problems.append(f"volume relative deviation {volume_relative:.6g} exceeds {VOLUME_RELATIVE_TOLERANCE:g}")

    mesh_bbox = _bbox(positions)
    bbox_error = max(
        abs(mesh_bbox[0] - shape_bbox[0]), abs(mesh_bbox[1] - shape_bbox[1]),
        abs(mesh_bbox[2] - shape_bbox[2]), abs(mesh_bbox[3] - shape_bbox[3]),
        abs(mesh_bbox[4] - shape_bbox[4]), abs(mesh_bbox[5] - shape_bbox[5]),
    )
    if bbox_error > BBOX_TOLERANCE_MM:
        problems.append(f"bounding-box deviation {bbox_error:.6g} mm exceeds {BBOX_TOLERANCE_MM:g}")

    return {
        "ok": not problems,
        "problems": problems,
        "finite_positions": finite_positions,
        "finite_normals": finite_normals,
        "indices_in_range": not any(index < 0 or index >= len(positions) for index in indices),
        "degenerate_triangle_count": degenerate,
        "boundary_edge_count": boundary,
        "nonmanifold_edge_count": nonmanifold,
        "inconsistent_winding_edge_count": inconsistent,
        "bbox_error_mm": bbox_error,
        "bbox_tolerance_mm": BBOX_TOLERANCE_MM,
        "shape_volume_mm3": shape_volume,
        "mesh_volume_mm3": mesh_volume,
        "volume_relative_deviation": volume_relative,
        "volume_relative_tolerance": VOLUME_RELATIVE_TOLERANCE,
        "crease_angle_deg": crease_angle_deg,
        "area_epsilon_mm2": AREA_EPSILON_MM2,
    }


def serialize_mesh(positions, normals, indices, *, linear, angular, crease):
    vertex_count = len(positions)
    triangle_count = len(indices) // 3
    header = HEADER.pack(MAGIC, VERSION, 0, vertex_count, triangle_count)
    # The compact payload contains only positions, normals and indices.  Settings
    # and source identity live in response headers/manifests.
    packed_positions = b"".join(struct.pack("<3f", *position) for position in positions)
    packed_normals = b"".join(struct.pack("<3f", *normal) for normal in normals)
    packed_indices = b"".join(struct.pack("<I", index) for index in indices)
    return header + packed_positions + packed_normals + packed_indices


def build_preview(
    step_path,
    *,
    source_sha256: str,
    source_bytes: int,
    linear: float,
    angular: float,
    crease: float,
) -> tuple[bytes, dict[str, Any]]:
    started = time.perf_counter()
    solid = import_step(step_path)
    import_time = time.perf_counter() - started
    if not solid.isValid() or len(solid.Solids()) != 1:
        raise InvalidGeometry("Preview source STEP is not exactly one valid solid.", details={"kind": "preview"})
    box = solid.BoundingBox()
    shape_bbox = [box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax]
    shape_volume = float(solid.Volume())
    tess_started = time.perf_counter()
    vertices, triangles = solid.tessellate(linear, angular)
    tessellation_time = time.perf_counter() - tess_started
    positions = [(float(v.x), float(v.y), float(v.z)) for v in vertices]
    triangles = [tuple(int(index) for index in tri) for tri in triangles]
    source_triangle_count = len(triangles)
    if len(positions) > protocol.MAX_PREVIEW_VERTICES or source_triangle_count > protocol.MAX_PREVIEW_TRIANGLES:
        raise InvalidGeometry(
            "Preview tessellation exceeds the vertex/triangle resource limit.",
            details={"vertices": len(positions), "triangles": source_triangle_count},
        )
    normals, areas = _triangle_data(positions, triangles)
    crease_started = time.perf_counter()
    out_positions, out_normals, out_indices = _crease_indices(
        positions, triangles, normals, areas, crease
    )
    crease_time = time.perf_counter() - crease_started
    validation_started = time.perf_counter()
    validation = _validate(
        out_positions, out_normals, out_indices,
        shape_bbox=shape_bbox, shape_volume=shape_volume, crease_angle_deg=crease,
    )
    validation_time = time.perf_counter() - validation_started
    if not validation["ok"]:
        raise InvalidGeometry(
            "Preview mesh validation failed.",
            details={"kind": "preview", "problems": validation["problems"]},
        )
    serialization_started = time.perf_counter()
    payload = serialize_mesh(out_positions, out_normals, out_indices,
                              linear=linear, angular=angular, crease=crease)
    serialization_time = time.perf_counter() - serialization_started
    if len(payload) > protocol.MAX_PREVIEW_ARTIFACT_BYTES:
        raise InvalidGeometry("Preview serialized size exceeds the resource limit.", details={"bytes": len(payload)})
    return payload, {
        "format": "indexed-mesh-v1",
        "format_version": VERSION,
        "source_sha256": source_sha256,
        "source_bytes": int(source_bytes),
        "linear_deflection_mm": linear,
        "angular_deflection_rad": angular,
        "crease_angle_deg": crease,
        "vertex_count": len(out_positions),
        "triangle_count": len(out_indices) // 3,
        "source_vertex_count": len(positions),
        "source_triangle_count": source_triangle_count,
        "bbox_mm": _bbox(out_positions),
        "shape_bbox_mm": shape_bbox,
        "shape_volume_mm3": shape_volume,
        "mesh_volume_mm3": validation["mesh_volume_mm3"],
        "validation": validation,
        "timing": {
            "import_ms": import_time * 1000,
            "tessellation_ms": tessellation_time * 1000,
            "normal_crease_ms": crease_time * 1000,
            "validation_ms": validation_time * 1000,
            "serialization_ms": serialization_time * 1000,
        },
    }
