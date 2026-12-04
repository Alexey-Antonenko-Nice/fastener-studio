"""Internal generation policy identifiers.

Kept in the domain layer so application-side artifact management can import it
without importing CadQuery or any geometry implementation.
"""
from __future__ import annotations
from enum import StrEnum


class GenerationPolicy(StrEnum):
    PRODUCTION = "production"
    DEVELOPMENT = "development"


__all__ = ["GenerationPolicy"]
