"""Explicit geometry-generation options.

Options are independent of the standard identity, nominal size, pitch, thread
coverage and dataset: the same options object can be applied to any resolved
fastener that this generator supports.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .errors import UnsupportedThreadRepresentation


class ThreadRepresentation(StrEnum):
    """Stable identifiers for the thread representations.

    ``SIMPLIFIED`` is implemented in M1.4.1. ``VISUAL`` and ``DETAILED`` are
    reserved and must fail explicitly rather than silently degrading.
    """

    SIMPLIFIED = "simplified"
    VISUAL = "visual"
    DETAILED = "detailed"


@dataclass(frozen=True, slots=True)
class GeometryOptions:
    """Generation options with explicit, stable semantics."""

    thread_representation: ThreadRepresentation = ThreadRepresentation.SIMPLIFIED

    def __post_init__(self) -> None:
        representation = self.thread_representation
        if isinstance(representation, str) and not isinstance(
            representation, ThreadRepresentation
        ):
            try:
                representation = ThreadRepresentation(representation)
            except ValueError as exc:
                raise UnsupportedThreadRepresentation(
                    f"Unknown thread representation {representation!r}; choose one of: "
                    + ", ".join(item.value for item in ThreadRepresentation)
                    + ".",
                    field="thread_representation",
                    details={"requested": str(self.thread_representation)},
                ) from exc
            object.__setattr__(self, "thread_representation", representation)
        if not isinstance(representation, ThreadRepresentation):
            raise UnsupportedThreadRepresentation(
                "thread_representation must be a ThreadRepresentation value.",
                field="thread_representation",
                details={"requested": repr(self.thread_representation)},
            )
        if representation not in {
            ThreadRepresentation.SIMPLIFIED,
            ThreadRepresentation.VISUAL,
        }:
            raise UnsupportedThreadRepresentation(
                f"Thread representation {representation.value!r} is not implemented "
                "in this milestone; 'simplified' and 'visual' are available.",
                field="thread_representation",
                details={
                    "requested": representation.value,
                    "implemented": ["simplified", "visual"],
                },
            )


__all__ = ["GeometryOptions", "ThreadRepresentation"]
