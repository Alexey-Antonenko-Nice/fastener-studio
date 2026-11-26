"""CAD worker subprocess infrastructure: protocol, client and concurrency gate."""

from .client import WorkerClient, WorkerCrash, WorkerError, WorkerProtocolError, WorkerTimeout
from .concurrency import (
    WorkerGate,
    WorkerSaturated,
    current_process_gate,
    get_process_gate,
    reset_process_gate,
)
from .protocol import DIAGNOSTIC_BOX_MM, PROTOCOL_VERSION

__all__ = [
    "DIAGNOSTIC_BOX_MM",
    "PROTOCOL_VERSION",
    "WorkerClient",
    "WorkerCrash",
    "WorkerError",
    "WorkerGate",
    "WorkerProtocolError",
    "WorkerSaturated",
    "WorkerTimeout",
    "current_process_gate",
    "get_process_gate",
    "reset_process_gate",
]
