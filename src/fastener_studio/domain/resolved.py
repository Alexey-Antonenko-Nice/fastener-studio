"""Typed resolved geometry definition produced by the standard resolver.

The resolved model is the only output of resolution and the only input the future
CAD generators may consume. It records the exact selected variant, which dataset
and standard edition produced every value, how each CAD dimension was selected
(explicit CAD value, nominal, or a documented limit policy), thread/length
semantics, provenance and production eligibility.

Numbers are unambiguous: lengths are exposed as ``value_um`` with a canonical
``value_mm`` string, angles as ``value_mdeg`` with ``value_deg``. There is no
field whose unit depends on a sibling field.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .classification import ComponentCategory
from .standards import StandardIdentity
from .units import format_degrees, format_mm


@dataclass(frozen=True, slots=True)
class ResolvedDimension:
    key: str
    kind: str  # "length" or "angle"
    value_um: int | None
    value_mdeg: int | None
    source: str  # "cad", "nominal" or "policy"
    modelling: str | None  # "midpoint", "minimum" or "maximum" when a policy was used

    def to_dict(self) -> dict[str, Any]:
        if self.kind == "angle":
            assert self.value_mdeg is not None
            return {
                "key": self.key,
                "kind": "angle",
                "value_mdeg": self.value_mdeg,
                "value_deg": format_degrees(self.value_mdeg),
                "source": self.source,
                "modelling": self.modelling,
            }
        assert self.value_um is not None
        return {
            "key": self.key,
            "kind": "length",
            "value_um": self.value_um,
            "value_mm": format_mm(self.value_um),
            "source": self.source,
            "modelling": self.modelling,
        }


@dataclass(frozen=True, slots=True)
class ResolvedVariant:
    head: str | None = None
    drive: str | None = None
    point: str | None = None
    nut_geometry: str | None = None
    washer_geometry: str | None = None
    form: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "head": self.head,
            "drive": self.drive,
            "point": self.point,
            "nut_geometry": self.nut_geometry,
            "washer_geometry": self.washer_geometry,
            "form": self.form,
        }
        return {key: value for key, value in payload.items() if value is not None}


@dataclass(frozen=True, slots=True)
class ThreadSpec:
    series: str
    direction: str
    tolerance_class: str | None
    diameter_um: int
    pitch_um: int
    coverage: str
    threaded_length_um: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "series": self.series,
            "direction": self.direction,
            "tolerance_class": self.tolerance_class,
            "nominal_major_diameter_um": self.diameter_um,
            "nominal_major_diameter_mm": format_mm(self.diameter_um),
            "pitch_um": self.pitch_um,
            "pitch_mm": format_mm(self.pitch_um),
            "coverage": self.coverage,
            "threaded_length_um": self.threaded_length_um,
            "threaded_length_mm": (
                format_mm(self.threaded_length_um)
                if self.threaded_length_um is not None
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class LengthSpec:
    nominal_um: int
    reference: str
    overall_um: int | None
    overall_source: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "nominal_um": self.nominal_um,
            "nominal_mm": format_mm(self.nominal_um),
            "reference": self.reference,
            "overall_um": self.overall_um,
            "overall_mm": (
                format_mm(self.overall_um) if self.overall_um is not None else None
            ),
            "overall_source": self.overall_source,
        }


@dataclass(frozen=True, slots=True)
class ResolvedProvenance:
    source_id: str
    verification_status: str
    verification_date: str | None
    verifier: str | None
    reuse_status: str
    reuse_notes: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "verification_status": self.verification_status,
            "verification_date": self.verification_date,
            "verifier": self.verifier,
            "reuse_status": self.reuse_status,
            "reuse_notes": self.reuse_notes,
        }


@dataclass(frozen=True, slots=True)
class ResolutionTrace:
    """How the dataset was chosen, recorded so a choice is never silent."""

    basis: str  # "explicit_standard" or "default_preference"
    considered_dataset_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "basis": self.basis,
            "considered_dataset_ids": list(self.considered_dataset_ids),
        }


@dataclass(frozen=True, slots=True)
class ResolvedFastener:
    category: ComponentCategory
    variant: ResolvedVariant
    selection: Mapping[str, Any]
    standard: StandardIdentity
    product_grade: str | None
    dimensions: Mapping[str, ResolvedDimension]
    thread: ThreadSpec | None
    length: LengthSpec | None
    provenance: ResolvedProvenance
    production_supported: bool
    production_blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    trace: ResolutionTrace

    def to_dict(self) -> dict[str, Any]:
        standard = self.standard
        return {
            "category": self.category.value,
            "variant": self.variant.to_dict(),
            "selection": dict(self.selection),
            "standard": {
                "designation": standard.designation,
                "system": standard.system,
                "number": standard.number,
                "part": standard.part,
                "edition": standard.edition,
                "form": standard.form,
                "dataset_id": standard.dataset_id,
                "schema_version": standard.schema_version,
                "dataset_revision": standard.dataset_revision,
            },
            "product_grade": self.product_grade,
            "dimensions": {
                key: dimension.to_dict() for key, dimension in self.dimensions.items()
            },
            "thread": self.thread.to_dict() if self.thread is not None else None,
            "length": self.length.to_dict() if self.length is not None else None,
            "provenance": self.provenance.to_dict(),
            "production_supported": self.production_supported,
            "production_blockers": list(self.production_blockers),
            "warnings": list(self.warnings),
            "resolution": self.trace.to_dict(),
        }
