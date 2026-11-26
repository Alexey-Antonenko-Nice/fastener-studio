"""Process-wide CAD worker concurrency gate.

The gate bounds how many CAD worker processes one *application process* may run
at the same time. It is deliberately not a queue: a request that finds no free
slot is refused immediately with a structured ``503`` so the caller can retry.

Scope note: the limit is per application process. Running several server
processes (several Waitress workers, several containers or several machines)
multiplies the effective number of CAD workers; the limit is not cluster-wide.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

from ..domain.errors import ApiError

DEFAULT_RETRY_AFTER_SECONDS = 1


class WorkerSaturated(ApiError):
    """No CAD worker slot is free in this application process."""

    status = 503
    code = "worker_saturated"

    def __init__(
        self,
        limit: int,
        retry_after_seconds: int = DEFAULT_RETRY_AFTER_SECONDS,
    ) -> None:
        super().__init__(
            "The CAD worker is busy: "
            f"{limit} concurrent CAD operation(s) are allowed per application process. "
            "Retry shortly.",
            details={"max_concurrent_workers": limit},
            headers={"Retry-After": str(int(retry_after_seconds))},
        )
        self.limit = limit
        self.retry_after_seconds = int(retry_after_seconds)


class WorkerGate:
    """Thread-safe counting gate; acquiring never blocks."""

    def __init__(self, limit: int) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError("worker limit must be an integer")
        if limit < 1:
            raise ValueError("worker limit must be at least 1")
        self._limit = limit
        self._lock = threading.Lock()
        self._in_use = 0

    @property
    def limit(self) -> int:
        return self._limit

    @property
    def in_use(self) -> int:
        with self._lock:
            return self._in_use

    @property
    def available(self) -> int:
        with self._lock:
            return self._limit - self._in_use

    def acquire(self) -> None:
        """Take one slot, or raise :class:`WorkerSaturated` without waiting."""

        with self._lock:
            if self._in_use >= self._limit:
                raise WorkerSaturated(self._limit)
            self._in_use += 1

    def release(self) -> None:
        with self._lock:
            if self._in_use <= 0:
                raise RuntimeError("worker gate released more times than it was acquired")
            self._in_use -= 1

    @contextmanager
    def slot(self) -> Iterator[None]:
        """Hold a slot for the duration of the block, releasing it on every exit path."""

        self.acquire()
        try:
            yield
        finally:
            self.release()


_process_gate: WorkerGate | None = None
_process_gate_lock = threading.Lock()


def get_process_gate(limit: int) -> WorkerGate:
    """Return the process-wide gate, creating it on first use.

    A different limit is only accepted while no CAD work is running, so tests
    and sequential reconfigurations cannot silently double capacity.
    """

    global _process_gate
    with _process_gate_lock:
        if _process_gate is None:
            _process_gate = WorkerGate(limit)
            return _process_gate
        if _process_gate.limit != limit:
            if _process_gate.in_use:
                raise RuntimeError(
                    "CAD worker concurrency limit changed while CAD work is running."
                )
            _process_gate = WorkerGate(limit)
        return _process_gate


def current_process_gate() -> WorkerGate | None:
    """The gate in use by this process, if one has been created."""

    return _process_gate


def reset_process_gate() -> None:
    """Drop the process gate. Intended for tests and for sequential reconfiguration."""

    global _process_gate
    with _process_gate_lock:
        _process_gate = None
