"""Shape measurement helpers shared by diagnostic geometry and STEP validation."""

from __future__ import annotations

from typing import Any

import cadquery as cq


def as_shape(obj: Any) -> Any:
    """Accept a Workplane, Solid or Compound and return the underlying shape."""

    return obj.val() if hasattr(obj, "val") else obj


def measure_shape(obj: Any) -> dict[str, Any]:
    shape = as_shape(obj)
    box = shape.BoundingBox()
    return {
        "valid": bool(shape.isValid()),
        "solid_count": len(shape.Solids()),
        "volume_mm3": float(shape.Volume()),
        "size_mm": [float(box.xlen), float(box.ylen), float(box.zlen)],
        "bbox_mm": {
            "xmin": float(box.xmin),
            "ymin": float(box.ymin),
            "zmin": float(box.zmin),
            "xmax": float(box.xmax),
            "ymax": float(box.ymax),
            "zmax": float(box.zmax),
        },
    }


__all__ = ["as_shape", "measure_shape", "cq"]
