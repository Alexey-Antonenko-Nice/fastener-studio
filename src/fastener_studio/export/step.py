"""STEP export and re-import verification.

Byte-identical STEP serialisation is explicitly not required: the kernel may emit
different entity ordering for the same geometry. Equivalence is established on
measured properties (solid count, validity, bounding box and volume) within the
tolerances documented below.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import cadquery as cq

from ..geometry.measure import measure_shape

BOUNDING_TOLERANCE_MM = 1e-6
VOLUME_RELATIVE_TOLERANCE = 1e-6


def export_step(shape: Any, path: Path | str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(shape, str(target))
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(f"STEP export produced no file at {target.name!r}.")
    return target


def import_step(path: Path | str) -> Any:
    return cq.importers.importStep(str(path)).val()


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compare_shapes(
    reference: Any,
    candidate: Any,
    *,
    bounding_tolerance_mm: float = BOUNDING_TOLERANCE_MM,
    volume_relative_tolerance: float = VOLUME_RELATIVE_TOLERANCE,
) -> dict[str, Any]:
    """Compare a shape with its re-imported counterpart."""

    a = measure_shape(reference)
    b = measure_shape(candidate)
    differences: list[str] = []

    if b["solid_count"] != a["solid_count"]:
        differences.append(
            f"solid count changed from {a['solid_count']} to {b['solid_count']}"
        )
    if not b["valid"]:
        differences.append("re-imported shape is not valid")
    for axis, first, second in zip(("x", "y", "z"), a["size_mm"], b["size_mm"]):
        delta = abs(first - second)
        if delta > bounding_tolerance_mm:
            differences.append(
                f"bounding-box {axis} differs by {delta:.9g} mm "
                f"(tolerance {bounding_tolerance_mm:g} mm)"
            )
    if a["volume_mm3"] > 0:
        relative = abs(a["volume_mm3"] - b["volume_mm3"]) / a["volume_mm3"]
        if relative > volume_relative_tolerance:
            differences.append(
                f"volume differs by {relative:.3g} relative "
                f"(tolerance {volume_relative_tolerance:g})"
            )

    return {
        "ok": not differences,
        "differences": differences,
        "reference": a,
        "candidate": b,
        "tolerances": {
            "bounding_mm": bounding_tolerance_mm,
            "volume_relative": volume_relative_tolerance,
        },
    }
