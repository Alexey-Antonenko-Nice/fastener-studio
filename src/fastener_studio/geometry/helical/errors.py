"""Errors for the isolated external helical-thread generator."""
from __future__ import annotations

from ..errors import GeometryError


class HelicalConstructionError(GeometryError):
    """A specific helical construction stage failed without silent repair."""

    code = "helical_construction_failure"

    def __init__(
        self,
        message: str,
        *,
        stage: str,
        field: str | None = None,
        details: dict | None = None,
    ) -> None:
        merged = dict(details or {})
        merged["stage"] = stage
        super().__init__(message, field=field, details=merged)


__all__ = ["HelicalConstructionError"]
