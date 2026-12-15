"""Unified internal generation service for all accepted fastener families.

This module is the CAD boundary. It must be imported only by the isolated CAD
worker, never by an HTTP request process.
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Mapping
import math

from OCP.BRep import BRep_Tool
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

from ..domain.classification import ComponentCategory, HeadGeometry
from ..domain.policy import GenerationPolicy
from ..domain.errors import DatasetNotProductionEligible
from ..domain.resolved import ResolvedFastener
from .countersunk_head import build_countersunk_fastener
from .errors import InvalidGeometry, UnsupportedComponentGeometry
from .hex_head import build_hex_head_fastener
from .hex_nut import build_hex_nut
from .options import GeometryOptions
from .set_screw import build_set_screw
from .socket_head import build_socket_head_fastener
from .button_head import build_button_head_fastener
from .washer import build_plain_washer
from ..inspection.pre_generation import inspect_resolved_requirements
from .validation import (
    validate_countersunk_geometry,
    validate_hex_head_geometry,
    validate_hex_nut_geometry,
    validate_set_screw_geometry,
    validate_socket_head_geometry,
    validate_button_head_geometry,
    validate_washer_geometry,
)


@dataclass(frozen=True, slots=True)
class GenerationResult:
    solid: Any
    category: str
    family: str
    generator: str
    dataset_id: str
    dataset_revision: str
    standard_designation: str
    standard_edition: str | None
    production_supported: bool
    requested_representation: str
    actual_representation: str
    resolved_identity: Mapping[str, Any]
    metadata: Mapping[str, Any]
    measurements: Mapping[str, Any]
    validation: Mapping[str, Any]


def _one_solid(shape: Any) -> Any:
    if hasattr(shape, "val"):
        shape = shape.val()
    solids = list(shape.Solids())
    if len(solids) != 1:
        raise InvalidGeometry(
            "Unified generation requires exactly one solid.",
            details={"solid_count": len(solids)},
        )
    solid = solids[0]
    # A one-solid Compound is safe only when every shell/face/edge/wire/vertex
    # belongs to that solid. Never silently discard independent stray topology.
    for label, getter in (
        ("shells", "Shells"),
        ("faces", "Faces"),
        ("edges", "Edges"),
        ("wires", "Wires"),
        ("vertices", "Vertices"),
    ):
        total = len(getattr(shape, getter)())
        owned = len(getattr(solid, getter)())
        if total != owned:
            raise InvalidGeometry(
                "Unified generation found stray geometry outside the intended solid.",
                details={"solid_count": 1, "topology": label, "total": total, "owned": owned},
            )
    return solid


def _free_edges(shape: Any) -> int:
    edges: TopTools_IndexedDataMapOfShapeListOfShape = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, edges)
    return sum(1 for i in range(1, edges.Extent() + 1) if edges.FindFromIndex(i).Extent() < 2)


def _common_validation(shape: Any) -> dict[str, Any]:
    if str(shape.ShapeType()) != "Solid":
        problems_early = [f"expected a Solid, got {shape.ShapeType()}"]
    else:
        problems_early = []
    solids = len(shape.Solids())
    shells = list(shape.Shells())
    volume = float(shape.Volume())
    box = shape.BoundingBox()
    problems: list[str] = list(problems_early)
    if solids != 1:
        problems.append(f"expected one solid, got {solids}")
    if not shape.isValid():
        problems.append("B-rep is invalid")
    if not BRepCheck_Analyzer(shape.wrapped).IsValid():
        problems.append("BRepCheck_Analyzer rejected the shape")
    if not math.isfinite(volume) or volume <= 0:
        problems.append("volume is not positive and finite")
    if len(shells) != 1:
        problems.append(f"expected one shell, got {len(shells)}")
    elif not BRep_Tool.IsClosed_s(shells[0].wrapped):
        problems.append("shell is not closed")
    coords = (box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax)
    if not all(math.isfinite(v) for v in coords):
        problems.append("bounding box is not finite")
    free = _free_edges(shape)
    if free:
        problems.append(f"found {free} free boundary edges")
    return {
        "ok": not problems,
        "problems": problems,
        "solid_count": solids,
        "shell_count": len(shells),
        "free_edge_count": free,
        "volume_mm3": volume,
        "bbox_mm": [*coords],
        "faces": len(shape.Faces()),
        "edges": len(shape.Edges()),
        "brepcheck": bool(BRepCheck_Analyzer(shape.wrapped).IsValid()),
    }


_FAMILY_BUILDERS = {
    ("headed_fastener", HeadGeometry.HEX.value): ("hex_head", build_hex_head_fastener, validate_hex_head_geometry),
    ("headed_fastener", HeadGeometry.FLANGED_HEX.value): ("flanged_hex", build_hex_head_fastener, validate_hex_head_geometry),
    ("headed_fastener", HeadGeometry.CYLINDRICAL.value): ("socket_head", build_socket_head_fastener, validate_socket_head_geometry),
    ("headed_fastener", HeadGeometry.BUTTON.value): ("button_head", build_button_head_fastener, validate_button_head_geometry),
    ("headed_fastener", HeadGeometry.FLANGED_BUTTON.value): ("flanged_button_head", build_button_head_fastener, validate_button_head_geometry),
    ("headed_fastener", HeadGeometry.COUNTERSUNK.value): ("countersunk", build_countersunk_fastener, validate_countersunk_geometry),
    ("washer", None): ("washer", build_plain_washer, validate_washer_geometry),
    ("nut", None): ("hex_nut", build_hex_nut, validate_hex_nut_geometry),
    ("set_screw", None): ("set_screw", build_set_screw, validate_set_screw_geometry),
}


def _dispatch(resolved: ResolvedFastener):
    category = resolved.category.value
    if resolved.category is ComponentCategory.HEADED_FASTENER:
        head = resolved.variant.head
        if head is None:
            raise UnsupportedComponentGeometry("Headed fastener has no head classification.", field="variant.head", dataset_id=resolved.standard.dataset_id)
        key = (category, head)
    else:
        key = (category, None)
    entry = _FAMILY_BUILDERS.get(key)
    if entry is None:
        raise UnsupportedComponentGeometry(
            "No accepted geometry generator matches this classification.",
            field="variant",
            dataset_id=resolved.standard.dataset_id,
            details={"category": category, "head": resolved.variant.head},
        )
    return entry


def generate_fastener(
    resolved: ResolvedFastener,
    options: GeometryOptions | None = None,
    policy: GenerationPolicy = GenerationPolicy.PRODUCTION,
) -> GenerationResult:
    """Generate one individual fastener through the unified CAD entry point."""

    options = options or GeometryOptions()
    if not isinstance(policy, GenerationPolicy):
        try:
            policy = GenerationPolicy(policy)
        except (ValueError, TypeError) as exc:
            raise UnsupportedComponentGeometry("Unknown generation policy.", field="policy", details={"policy": str(policy)}) from exc
    inspect_resolved_requirements(resolved)
    if policy is GenerationPolicy.PRODUCTION and not resolved.production_supported:
        raise DatasetNotProductionEligible(
            "Production generation rejected a dataset that is not production eligible.",
            field="production_supported",
            dataset_id=resolved.standard.dataset_id,
            details={"blockers": list(resolved.production_blockers)},
        )
    generator_name, builder, validator = _dispatch(resolved)
    geometry = builder(resolved, options) if generator_name != "washer" else builder(resolved)
    shape = _one_solid(geometry.solid)
    common = _common_validation(shape)
    if not common["ok"]:
        raise InvalidGeometry(
            "Unified solid-output validation failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"problems": common["problems"], "generator": generator_name},
        )
    # Family-specific validation uses the normalized geometry object while preserving metadata.
    if hasattr(geometry, "solid"):
        family_geometry = type(geometry)(solid=shape, metadata=geometry.metadata) if hasattr(type(geometry), "__dataclass_fields__") else geometry
    else:
        family_geometry = geometry
    family_validation = validator(family_geometry, resolved)
    if not family_validation.get("ok", False):
        raise InvalidGeometry(
            "Family-specific geometry validation failed.",
            dataset_id=resolved.standard.dataset_id,
            details={"problems": family_validation.get("problems", []), "generator": generator_name},
        )
    metadata = dict(family_geometry.metadata)
    requested = metadata.get("requested_thread_representation", options.thread_representation.value)
    actual = metadata.get("actual_thread_representation", metadata.get("thread_representation", "not_applicable"))
    identity = {
        "selection": dict(resolved.selection),
        "standard": resolved.standard.designation,
        "dataset_id": resolved.standard.dataset_id,
        "dataset_revision": resolved.standard.dataset_revision,
        "resolved_dimensions": {k: v.to_dict() for k, v in resolved.dimensions.items()},
    }
    return GenerationResult(
        solid=shape,
        category=resolved.category.value,
        family=generator_name,
        generator=str(metadata.get("generator", generator_name)),
        dataset_id=resolved.standard.dataset_id,
        dataset_revision=resolved.standard.dataset_revision,
        standard_designation=resolved.standard.designation,
        standard_edition=resolved.standard.edition,
        production_supported=resolved.production_supported,
        requested_representation=requested,
        actual_representation=actual,
        resolved_identity=identity,
        metadata=metadata,
        measurements=common,
        validation={"common": common, "family": family_validation},
    )


__all__ = ["GenerationPolicy", "GenerationResult", "generate_fastener"]
