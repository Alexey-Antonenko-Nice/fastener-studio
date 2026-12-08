"""Structured diagnostics and results for external helical construction."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .parameters import ConstructionParameters, ConstructionStrategy, HelicalProfile


@dataclass(frozen=True, slots=True)
class HelicalDiagnostics:
    strategy: ConstructionStrategy
    algorithm_revision: str
    profile: HelicalProfile
    construction: ConstructionParameters
    block_count: int | None
    stage: str
    free_edge_count: int | None
    solid_count: int | None
    shell_count: int | None
    bbox_mm: dict[str, float] | None
    volume_mm3: float | None
    timings_ms: dict[str, float] = field(default_factory=dict)
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HelicalThreadResult:
    solid: Any
    diagnostics: HelicalDiagnostics


__all__ = ["HelicalDiagnostics", "HelicalThreadResult"]
