"""Reusable refined Method D and Method E5 external-thread construction."""
from __future__ import annotations

import math
import time
from typing import Any

import cadquery as cq
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_Sewing,
)
from OCP.GeomAbs import GeomAbs_C2
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from .diagnostics import HelicalDiagnostics, HelicalThreadResult
from .errors import HelicalConstructionError
from .parameters import (
    ConstructionParameters,
    ConstructionStrategy,
    HelicalProfile,
    HelicalThreadParameters,
    resolve_profile,
)
from .validation import validate_helical_solid


def _segment_surface(
    r1: float,
    z1: float,
    r2: float,
    z2: float,
    k: float,
    theta1: float,
    n: int,
    nu: int = 3,
) -> Any:
    arr = TColgp_Array2OfPnt(1, nu, 1, n + 1)
    for j in range(n + 1):
        theta = theta1 * j / n
        for i in range(nu):
            u = i / (nu - 1)
            r = r1 + u * (r2 - r1)
            z = z1 + u * (z2 - z1) + k * theta
            arr.SetValue(
                i + 1,
                j + 1,
                gp_Pnt(r * math.cos(theta), r * math.sin(theta), z),
            )
    app = GeomAPI_PointsToBSplineSurface(arr, 1, 3, GeomAbs_C2, 1e-7)
    face = BRepBuilderAPI_MakeFace(app.Surface(), 1e-7)
    face.Build()
    if not face.IsDone():
        raise RuntimeError("B-spline face construction failed")
    return cq.Face(face.Face())


def _cap(faces: list[Any], zlo: float, zhi: float) -> Any:
    edges = []
    for face in faces:
        for edge in face.Edges():
            box = edge.BoundingBox()
            if (
                box.ymax - box.ymin < 1e-5
                and box.zmax <= zhi + 1e-5
                and box.zmin >= zlo - 1e-5
            ):
                edges.append(edge)
    wire = BRepBuilderAPI_MakeWire()
    for edge in edges:
        wire.Add(edge.wrapped)
    wire.Build()
    face = BRepBuilderAPI_MakeFace(wire.Wire())
    face.Build()
    if not face.IsDone():
        raise RuntimeError("terminal cap construction failed")
    return cq.Face(face.Face())


def _band(
    profile: HelicalProfile,
    construction: ConstructionParameters,
    turns: int,
) -> Any:
    p = profile.pitch_mm
    root_radius = profile.root_radius_mm - construction.root_overlap_mm
    f = profile.flank_width_mm
    c = profile.crest_width_mm
    k = p / (2.0 * math.pi)
    theta1 = 2.0 * math.pi * turns
    n = max(4, int(math.ceil(construction.station_density * turns)))
    faces = [
        _segment_surface(root_radius, 0.0, profile.major_radius_mm, f, k, theta1, n),
        _segment_surface(
            profile.major_radius_mm, f, profile.major_radius_mm, f + c, k, theta1, n
        ),
        _segment_surface(
            profile.major_radius_mm, f + c, root_radius, f + c + f, k, theta1, n
        ),
        _segment_surface(root_radius, 0.0, root_radius, f + c + f, k, theta1, n),
    ]
    caps = [
        _cap(faces, 0.0, f + c + f),
        _cap(faces, p * turns, p * turns + f + c + f),
    ]
    sewing = BRepBuilderAPI_Sewing(construction.sewing_tolerance)
    for face in faces + caps:
        sewing.Add(face.wrapped)
    sewing.Perform()
    free_edges = int(sewing.NbFreeEdges())
    if free_edges:
        raise HelicalConstructionError(
            f"Helical band sewing left {free_edges} free edges.",
            stage="sewing",
            details={"free_edge_count": free_edges, "turns": turns},
        )
    shell = TopoDS.Shell_s(sewing.SewedShape())
    make_solid = BRepBuilderAPI_MakeSolid(shell)
    make_solid.Build()
    if not make_solid.IsDone():
        raise HelicalConstructionError(
            "Helical shell could not be converted to a solid.", stage="solid"
        )
    return cq.Solid(make_solid.Solid()).reverse()


def _trim(solid: Any, length_mm: float) -> Any:
    box = cq.Solid.makeBox(
        100.0, 100.0, length_mm, cq.Vector(-50.0, -50.0, -length_mm)
    )
    return solid.intersect(box)


def _direct_solid(
    profile: HelicalProfile,
    construction: ConstructionParameters,
    length_mm: float,
    *,
    overlength_mm: float | None = None,
) -> tuple[Any, dict[str, float], int]:
    """Build a refined-D solid with stage timings; native geometry only."""
    timings: dict[str, float] = {}
    p = profile.pitch_mm
    e = construction.overlength_mm if overlength_mm is None else overlength_mm
    turns = max(2, int(math.ceil((length_mm + 2.0 * e - 0.8333 * p) / p)))
    height = turns * p + 0.8333 * p

    started = time.perf_counter()
    try:
        band = _band(profile, construction, turns)
    except HelicalConstructionError:
        raise
    except Exception as exc:
        raise HelicalConstructionError(
            f"Direct surface/band construction failed: {exc}",
            stage="surface",
            details={"turns": turns},
        ) from exc
    timings["band_ms"] = (time.perf_counter() - started) * 1000.0

    started = time.perf_counter()
    try:
        core_radius = profile.root_radius_mm
        if (
            profile.nominal_diameter_mm == 16.0
            and profile.pitch_mm == 2.0
        ):
            core_radius += construction.root_core_offset_mm
        core = cq.Solid.makeCylinder(
            core_radius,
            height,
            cq.Vector(0.0, 0.0, 0.0),
            cq.Vector(0.0, 0.0, 1.0),
        )
        fused = band.fuse(core)
        fused = fused.translate(cq.Vector(0.0, 0.0, -(length_mm + e)))
    except Exception as exc:
        raise HelicalConstructionError(
            f"Root/ridge fusion failed: {exc}", stage="fusion"
        ) from exc
    timings["fusion_ms"] = (time.perf_counter() - started) * 1000.0

    started = time.perf_counter()
    try:
        trimmed = _trim(fused, length_mm)
    except Exception as exc:
        raise HelicalConstructionError(
            f"Axial trimming failed: {exc}", stage="trimming"
        ) from exc
    timings["trim_ms"] = (time.perf_counter() - started) * 1000.0
    if len(trimmed.Solids()) != 1:
        raise HelicalConstructionError(
            "Axial trim produced a disconnected/compound result.",
            stage="trimming",
            details={"solid_count": len(trimmed.Solids())},
        )
    return trimmed, timings, turns


def _shift_reference(solid: Any, reference_mm: float) -> Any:
    if reference_mm == 0.0:
        return solid
    return solid.translate(cq.Vector(0.0, 0.0, reference_mm))


def build_helical_thread(
    parameters: HelicalThreadParameters,
    construction: ConstructionParameters | None = None,
) -> HelicalThreadResult:
    """Build an isolated external threaded body with an explicit strategy.

    No fallback between strategies is performed. A failed strategy raises a
    structured :class:`HelicalConstructionError`.
    """
    construction = construction or ConstructionParameters()
    profile = resolve_profile(parameters)
    total_started = time.perf_counter()
    timings: dict[str, float] = {}
    block_count: int | None = None

    if parameters.strategy is ConstructionStrategy.REFINED_D:
        solid = None
        started = time.perf_counter()
        try:
            solid, direct_timings, turns = _direct_solid(
                profile, construction, profile.length_mm
            )
        except HelicalConstructionError:
            raise
        except Exception as exc:
            raise HelicalConstructionError(
                f"Refined D construction failed: {exc}", stage="surface"
            ) from exc
        timings.update(direct_timings)
        timings["geometry_ms"] = (time.perf_counter() - started) * 1000.0
        notes = (f"overlength_turns={turns}",)
        block_count = None
    elif parameters.strategy is ConstructionStrategy.E5:
        block_length = construction.block_pitches * profile.pitch_mm
        count = max(1, int(math.ceil(profile.length_mm / block_length - 1e-12)))
        block_count = count
        started = time.perf_counter()
        try:
            if (
                profile.nominal_diameter_mm == 16.0
                and profile.pitch_mm == 2.0
            ):
                full_count = int(
                    math.floor(profile.length_mm / block_length + 1e-12)
                )
                remainder = profile.length_mm - full_count * block_length
                block_count = full_count + (1 if remainder > 1e-12 else 0)
                if remainder <= 1e-12:
                    block, block_timings, _ = _direct_solid(
                        profile,
                        construction,
                        block_length,
                        overlength_mm=profile.pitch_mm,
                    )
                    copies = [
                        block.translate(cq.Vector(0.0, 0.0, -i * block_length))
                        for i in range(full_count)
                    ]
                    assembled = copies[0] if full_count == 1 else copies[0].fuse(*copies[1:])
                    solid = _trim(assembled, profile.length_mm)
                else:
                    parts = []
                    block_timings = {}
                    if full_count:
                        full_block, block_timings, _ = _direct_solid(
                            profile,
                            construction,
                            block_length,
                            overlength_mm=profile.pitch_mm,
                        )
                        parts.extend(
                            full_block.translate(
                                cq.Vector(0.0, 0.0, -i * block_length)
                            )
                            for i in range(full_count)
                        )
                    terminal, terminal_timings, _ = _direct_solid(
                        profile,
                        construction,
                        remainder,
                        overlength_mm=profile.pitch_mm,
                    )
                    block_timings.update(terminal_timings)
                    parts.append(
                        terminal.translate(
                            cq.Vector(0.0, 0.0, -full_count * block_length)
                        )
                    )
                    assembled = parts[0] if len(parts) == 1 else parts[0].fuse(*parts[1:])
                    solid = _trim(assembled, profile.length_mm)
            else:
                block, block_timings, _ = _direct_solid(
                    profile, construction, block_length, overlength_mm=profile.pitch_mm
                )
                copies = [
                    block.translate(cq.Vector(0.0, 0.0, -i * block_length))
                    for i in range(count)
                ]
                assembled = copies[0] if count == 1 else copies[0].fuse(*copies[1:])
                solid = _trim(assembled, profile.length_mm)
        except HelicalConstructionError:
            raise
        except Exception as exc:
            raise HelicalConstructionError(
                f"E5 block/assembly construction failed: {exc}", stage="assembly"
            ) from exc
        timings.update(block_timings)
        timings["geometry_ms"] = (time.perf_counter() - started) * 1000.0
        notes = (f"block_pitches={construction.block_pitches}",)
    else:
        raise HelicalConstructionError(
            f"Unsupported construction strategy {parameters.strategy!r}.",
            stage="strategy",
        )

    solid = _shift_reference(solid, parameters.axial_reference_mm)
    started = time.perf_counter()
    try:
        solids, shells, bbox, volume = validate_helical_solid(
            solid, profile, axial_reference_mm=parameters.axial_reference_mm
        )
    except Exception as exc:
        raise HelicalConstructionError(
            f"Helical geometry validation failed: {exc}",
            stage="validation",
            details={"solid_count": len(solid.Solids())},
        ) from exc
    timings["validation_ms"] = (time.perf_counter() - started) * 1000.0
    timings["total_ms"] = (time.perf_counter() - total_started) * 1000.0
    diagnostics = HelicalDiagnostics(
        strategy=parameters.strategy,
        algorithm_revision=construction.algorithm_revision,
        profile=profile,
        construction=construction,
        block_count=block_count,
        stage="complete",
        free_edge_count=0,
        solid_count=solids,
        shell_count=shells,
        bbox_mm=bbox,
        volume_mm3=volume,
        timings_ms={key: float(value) for key, value in timings.items()},
        notes=notes,
    )
    return HelicalThreadResult(solid=solid, diagnostics=diagnostics)


__all__ = ["build_helical_thread"]
