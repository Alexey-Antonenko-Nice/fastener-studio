"""CAD worker subprocess infrastructure."""

from .client import WorkerClient, WorkerCrash, WorkerError, WorkerProtocolError, WorkerTimeout
from .protocol import DIAGNOSTIC_BOX_MM, PROTOCOL_VERSION

__all__ = [
    "DIAGNOSTIC_BOX_MM",
    "PROTOCOL_VERSION",
    "WorkerClient",
    "WorkerCrash",
    "WorkerError",
    "WorkerProtocolError",
    "WorkerTimeout",
]
