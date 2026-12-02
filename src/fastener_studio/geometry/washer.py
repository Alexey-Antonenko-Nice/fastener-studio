"""Independent parametric plain-washer generator.

Supports the existing ``flat`` and ``large_flat`` washer geometries from one
generator. It has no thread construction and does not depend on the headed
external-body builder.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

import cadquery as cq

from ..domain.classification import ComponentCategory, WasherGeometry
from ..domain.resolved import ResolvedFastener
from .errors import (
    CadKernelFailure,
    InconsistentGeometryDimension,
    InvalidGeometry,
    MissingGeometryDimension,
    UnsupportedComponentGeometry,
    UnsupportedThreadRepresentation,
)
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres

MIN_WALL_EPSILON_MM = 1e-6
GEOMETRY_CHECK_TOLERANCE_MM = 1e-6
ANALYTICAL_VOLUME_RELATIVE_TOLERANCE = 1e-6

COORDINATE_SYSTEM = {
    "axis": "Z",
    "origin": "centre_of_lower_bearing_plane",
    "lower_bearing_plane": "Z=0",
    "upper_bearing_plane": "Z=thickness",
    "direction": "+Z",
    "units": "mm",
}

SERIES_BY_GEOMETRY = {
    WasherGeometry.FLAT.value: "normal",
    WasherGeometry.LARGE_FLAT.value: "large",
}


@dataclass(frozen=True, slots=True)
class WasherGeometry:
    solid: Any
    metadata: Mapping[str, Any]


def _length(resolved: ResolvedFastener, key: str) -> float:
    dimension = resolved.dimensions.get(key)
    if dimension is None or dimension.value_um is None:
        raise MissingGeometryDimension(
            f"Resolved washer does not provide the dimension {key!r}.",
            field=key,
            dataset_id=resolved.standard.dataset_id,
            details={"missing": [key]},
        )
    if dimension.kind != "length":
        raise InconsistentGeometryDimension(
            f"Dimension {key!r} is not a length.",
            field=key,
            dataset_id=resolved.standard.dataset_id,
        )
    return micrometres_to_millimetres(dimension.value_um)


def _revolve_profile(points: list[tuple[float, float]]) -> cq.Workplane:
    edges: list[cq.Edge] = []
    for first, second in zip(points, points[1:]):
        edges.append(
            cq.Edge.makeLine(
                cq.Vector(first[0], 0.0, first[1]),
                cq.Vector(second[0], 0.0, second[1]),
            )
        )
    edges.append(
        cq.Edge.makeLine(
            cq.Vector(points[-1][0], 0.0, points[-1][1]),
            cq.Vector(points[0][0], 0.0, points[0][1]),
        )
    )
    wire = cq.Wire.assembleEdges(edges)
    face = cq.Face.makeFromWires(wire)
    solid = cq.Solid.revolve(
        face, 360.0, cq.Vector(0.0, 0.0, 0.0), cq.Vector(0.0, 0.0, 1.0)
    )
    return cq.Workplane("XY").add(solid)


def build_plain_washer(
    resolved: ResolvedFastener, options: GeometryOptions | None = None
) -> WasherGeometry:
    """Build a normal- or large-series plain washer from a resolved definition."""

    options = options or GeometryOptions()
    if resolved.category is not ComponentCategory.WASHER:
        raise UnsupportedComponentGeometry(
            "This generator supports washers only.",
            field="category",
            dataset_id=resolved.standard.dataset_id,
            details={"category": resolved.category.value},
        )
    if resolved.variant.washer_geometry not in SERIES_BY_GEOMETRY:
        raise UnsupportedComponentGeometry(
            "Only plain flat and large-flat washers are supported.",
            field="variant.geometry",
            dataset_id=resolved.standard.dataset_id,
            details={"geometry": resolved.variant.washer_geometry},
        )
    unsupported = sorted(set(resolved.dimensions) - {"hole_diameter", "external_diameter", "thickness"})
    if unsupported:
        raise UnsupportedComponentGeometry(
            "The plain washer generator does not support the resolved washer dimension(s): "
            + ", ".join(unsupported)
            + ". Optional edge chamfers are deferred.",
            field=unsupported[0],
            dataset_id=resolved.standard.dataset_id,
            details={"unsupported_dimensions": unsupported},
        )
    if options.thread_representation is not ThreadRepresentation.SIMPLIFIED:
        raise UnsupportedThreadRepresentation(
            "A plain washer has no thread geometry; non-default thread representations are not applicable.",
            field="thread_representation",
            dataset_id=resolved.standard.dataset_id,
            details={"requested": options.thread_representation.value},
        )

    outer_mm = _length(resolved, "external_diameter")
    inner_mm = _length(resolved, "hole_diameter")
    thickness_mm = _length(resolved, "thickness")
    if outer_mm <= 0 or inner_mm <= 0 or thickness_mm <= 0:
        raise InconsistentGeometryDimension(
            "Washer diameters and thickness must be positive.",
            field="external_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if inner_mm >= outer_mm:
        raise InconsistentGeometryDimension(
            "The washer hole diameter must be smaller than the external diameter.",
            field="hole_diameter",
            dataset_id=resolved.standard.dataset_id,
        )
    if outer_mm / 2.0 - inner_mm / 2.0 <= MIN_WALL_EPSILON_MM:
        raise InconsistentGeometryDimension(
            "The washer radial wall must be positive.",
            field="external_diameter",
            dataset_id=resolved.standard.dataset_id,
        )

    try:
        shape = _revolve_profile(
            [
                (inner_mm / 2.0, 0.0),
                (outer_mm / 2.0, 0.0),
                (outer_mm / 2.0, thickness_mm),
                (inner_mm / 2.0, thickness_mm),
            ]
        ).val()
    except Exception as exc:  # noqa: BLE001
        raise CadKernelFailure(
            "The CAD kernel failed while constructing the plain washer.",
            dataset_id=resolved.standard.dataset_id,
            details={"reason": exc.__class__.__name__},
        ) from exc

    if not shape.isValid() or len(shape.Solids()) != 1 or shape.Volume() <= 0:
        raise InvalidGeometry(
            "The washer generator did not produce exactly one valid solid with positive volume.",
            dataset_id=resolved.standard.dataset_id,
            details={
                "solid_count": len(shape.Solids()),
                "valid": bool(shape.isValid()),
                "volume_mm3": float(shape.Volume()),
            },
        )

    box = shape.BoundingBox()
    analytical = math.pi * thickness_mm * (outer_mm**2 - inner_mm**2) / 4.0
    for name, actual, expected in (
        ("zmin", box.zmin, 0.0),
        ("zmax", box.zmax, thickness_mm),
        ("xlen", box.xlen, outer_mm),
        ("ylen", box.ylen, outer_mm),
    ):
        if abs(actual - expected) > GEOMETRY_CHECK_TOLERANCE_MM:
            raise InvalidGeometry(
                f"Generated washer bounding box check {name!r} failed.",
                dataset_id=resolved.standard.dataset_id,
                details={"actual": actual, "expected": expected},
            )

    series = SERIES_BY_GEOMETRY[resolved.variant.washer_geometry]
    associated_um = resolved.selection.get("diameter_um")
    metadata = {
        "generator": "plain_washer",
        "units": "mm",
        "coordinate_system": dict(COORDINATE_SYSTEM),
        "washer_geometry": resolved.variant.washer_geometry,
        "washer_series": series,
        "washer_form": resolved.variant.form,
        "associated_fastener_diameter_mm": (
            micrometres_to_millimetres(associated_um) if associated_um is not None else None
        ),
        "outer_diameter_mm": outer_mm,
        "inner_diameter_mm": inner_mm,
        "thickness_mm": thickness_mm,
        "radial_wall_mm": (outer_mm - inner_mm) / 2.0,
        "analytical_volume_mm3": analytical,
        "thread_representation": "not_applicable",
        "requested_thread_representation": options.thread_representation.value,
        "actual_thread_representation": "not_applicable",
        "thread_envelope": None,
        "non_helical": True,
        "functional_thread": False,
        "thread_applicable": False,
        "production_supported": resolved.production_supported,
        "dataset_id": resolved.standard.dataset_id,
        "standard_designation": resolved.standard.designation,
        "standard_edition": resolved.standard.edition,
        "standard_schema_version": resolved.standard.schema_version,
        "dataset_revision": resolved.standard.dataset_revision,
        "notes": [
            "Plain washer geometry has no external or internal thread.",
            "Synthetic dimensions only; no ISO/DIN conformity or manufacturing claim.",
            "Optional edge chamfers are not implemented in this milestone.",
        ],
    }
    return WasherGeometry(solid=shape, metadata=metadata)


__all__ = ["COORDINATE_SYSTEM", "WasherGeometry", "build_plain_washer"]
