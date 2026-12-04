"""JSON wire representation of validated resolved definitions.

Trusted internal CAD-boundary format only: no CadQuery/OCP objects and no
executable content. The worker reconstructs typed domain records from this data.
"""

from __future__ import annotations

from typing import Any, Mapping

from .classification import ComponentCategory
from .resolved import (
    LengthSpec,
    ResolutionTrace,
    ResolvedDimension,
    ResolvedFastener,
    ResolvedProvenance,
    ResolvedVariant,
    ThreadSpec,
)
from .standards import StandardIdentity

_TOP_KEYS = {
    "category",
    "variant",
    "selection",
    "standard",
    "product_grade",
    "dimensions",
    "thread",
    "length",
    "provenance",
    "production_supported",
    "production_blockers",
    "warnings",
    "trace",
}


def resolved_to_wire(resolved: ResolvedFastener) -> dict[str, Any]:
    return {
        "category": resolved.category.value,
        "variant": dict(resolved.variant.to_dict()),
        "selection": dict(resolved.selection),
        "standard": {
            "system": resolved.standard.system,
            "number": resolved.standard.number,
            "part": resolved.standard.part,
            "edition": resolved.standard.edition,
            "form": resolved.standard.form,
            "dataset_id": resolved.standard.dataset_id,
            "schema_version": resolved.standard.schema_version,
            "dataset_revision": resolved.standard.dataset_revision,
        },
        "product_grade": resolved.product_grade,
        "dimensions": {key: value.to_dict() for key, value in resolved.dimensions.items()},
        "thread": resolved.thread.to_dict() if resolved.thread is not None else None,
        "length": resolved.length.to_dict() if resolved.length is not None else None,
        "provenance": resolved.provenance.to_dict(),
        "production_supported": resolved.production_supported,
        "production_blockers": list(resolved.production_blockers),
        "warnings": list(resolved.warnings),
        "trace": resolved.trace.to_dict(),
    }


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object.")
    return value


def resolved_from_wire(data: Any) -> ResolvedFastener:
    """Reconstruct a typed resolved definition from the bounded JSON form."""

    payload = _mapping(data, "resolved")
    unknown = set(payload) - _TOP_KEYS
    if unknown:
        raise ValueError("Unknown resolved field(s): " + ", ".join(sorted(unknown)))
    missing = _TOP_KEYS - set(payload)
    if missing:
        raise ValueError("Missing resolved field(s): " + ", ".join(sorted(missing)))

    standard_data = _mapping(payload["standard"], "resolved.standard")
    standard = StandardIdentity(
        system=str(standard_data["system"]),
        number=str(standard_data["number"]),
        part=standard_data.get("part"),
        edition=str(standard_data["edition"]),
        form=standard_data.get("form"),
        dataset_id=str(standard_data["dataset_id"]),
        schema_version=str(standard_data["schema_version"]),
        dataset_revision=str(standard_data["dataset_revision"]),
    )
    variant_data = _mapping(payload["variant"], "resolved.variant")
    variant = ResolvedVariant(
        head=variant_data.get("head"),
        drive=variant_data.get("drive"),
        point=variant_data.get("point"),
        nut_geometry=variant_data.get("nut_geometry"),
        washer_geometry=variant_data.get("washer_geometry"),
        form=variant_data.get("form"),
    )
    dimensions: dict[str, ResolvedDimension] = {}
    for key, raw in _mapping(payload["dimensions"], "resolved.dimensions").items():
        item = _mapping(raw, f"resolved.dimensions.{key}")
        dimensions[str(key)] = ResolvedDimension(
            key=str(item.get("key", key)),
            kind=str(item["kind"]),
            value_um=item.get("value_um"),
            value_mdeg=item.get("value_mdeg"),
            source=str(item["source"]),
            modelling=item.get("modelling"),
        )
    thread = None
    if payload["thread"] is not None:
        data_thread = _mapping(payload["thread"], "resolved.thread")
        thread = ThreadSpec(
            series=str(data_thread["series"]),
            direction=str(data_thread["direction"]),
            tolerance_class=data_thread.get("tolerance_class"),
            diameter_um=int(data_thread["nominal_major_diameter_um"]),
            pitch_um=int(data_thread["pitch_um"]),
            coverage=str(data_thread["coverage"]),
            threaded_length_um=data_thread.get("threaded_length_um"),
        )
    length = None
    if payload["length"] is not None:
        data_length = _mapping(payload["length"], "resolved.length")
        length = LengthSpec(
            nominal_um=int(data_length["nominal_um"]),
            reference=str(data_length["reference"]),
            overall_um=data_length.get("overall_um"),
            overall_source=data_length.get("overall_source"),
        )
    provenance_data = _mapping(payload["provenance"], "resolved.provenance")
    provenance = ResolvedProvenance(
        source_id=str(provenance_data["source_id"]),
        verification_status=str(provenance_data["verification_status"]),
        verification_date=provenance_data.get("verification_date"),
        verifier=provenance_data.get("verifier"),
        reuse_status=str(provenance_data["reuse_status"]),
        reuse_notes=provenance_data.get("reuse_notes"),
    )
    trace_data = _mapping(payload["trace"], "resolved.trace")
    trace = ResolutionTrace(
        basis=str(trace_data["basis"]),
        considered_dataset_ids=tuple(
            str(item) for item in trace_data["considered_dataset_ids"]
        ),
    )
    return ResolvedFastener(
        category=ComponentCategory(str(payload["category"])),
        variant=variant,
        selection=_mapping(payload["selection"], "resolved.selection"),
        standard=standard,
        product_grade=payload.get("product_grade"),
        dimensions=dimensions,
        thread=thread,
        length=length,
        provenance=provenance,
        production_supported=bool(payload["production_supported"]),
        production_blockers=tuple(str(x) for x in payload["production_blockers"]),
        warnings=tuple(str(x) for x in payload["warnings"]),
        trace=trace,
    )


__all__ = ["resolved_from_wire", "resolved_to_wire"]
