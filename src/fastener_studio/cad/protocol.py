"""Wire protocol between the application process and the isolated CAD worker.

Framing: exactly one JSON object on the worker's stdin, exactly one JSON object
on its stdout. There is no shell, no client-supplied path and no operation that
accepts free-form parameters in M1.1, so client input can never reach the CAD
kernel as code or as a filesystem location.
"""

from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = 1

# The diagnostic solid is fixed and deliberately not configurable.
DIAGNOSTIC_BOX_MM: tuple[float, float, float] = (40.0, 20.0, 10.0)

MAX_REQUEST_BYTES = 65536
MAX_RESPONSE_BYTES = 1_048_576
MAX_STDERR_CAPTURE_BYTES = 65_536
MAX_STEP_ARTIFACT_BYTES = 16 * 1024 * 1024
MAX_PREVIEW_ARTIFACT_BYTES = 32 * 1024 * 1024
MAX_PREVIEW_VERTICES = 500_000
MAX_PREVIEW_TRIANGLES = 750_000
PREVIEW_FORMAT = "indexed-mesh-v1"
PREVIEW_FORMAT_VERSION = 1
PREVIEW_LINEAR_DEFLECTION_MM = 0.02
PREVIEW_ANGULAR_DEFLECTION_RAD = 0.2
PREVIEW_CREASE_ANGLE_DEG = 35.0

# Operation name -> accepted parameter names (empty for every M1.1 operation).
OPERATIONS: dict[str, frozenset[str]] = {
    "ping": frozenset(),
    "diagnostic_box": frozenset(),
    "generate_fastener": frozenset(
        {"resolved", "options", "request_id", "trusted_development"}
    ),
    "tessellate_artifact": frozenset(
        {"source_sha256", "source_bytes", "linear_deflection", "angular_deflection", "crease_angle_deg"}
    ),
}


class WorkerRequestError(ValueError):
    """The request violates the worker contract."""


class ProtocolViolation(ValueError):
    """The worker response violates the worker contract."""


def encode_request(op: str, params: dict[str, Any] | None = None) -> bytes:
    if op not in OPERATIONS:
        raise WorkerRequestError(f"Unknown operation {op!r}.")
    params = dict(params or {})
    unknown = sorted(set(params) - OPERATIONS[op])
    if unknown:
        raise WorkerRequestError(
            f"Operation {op!r} does not accept parameter(s): {', '.join(unknown)}."
        )
    payload = {"protocol": PROTOCOL_VERSION, "op": op, "params": params}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(raw) > MAX_REQUEST_BYTES:
        raise WorkerRequestError("Request exceeds the worker request size limit.")
    return raw


def decode_request(raw: bytes) -> tuple[str, dict[str, Any]]:
    if not raw:
        raise WorkerRequestError("Empty request.")
    if len(raw) > MAX_REQUEST_BYTES:
        raise WorkerRequestError("Request exceeds the worker request size limit.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkerRequestError("Request is not valid UTF-8.") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WorkerRequestError(
            f"Request is not valid JSON (line {exc.lineno}, column {exc.colno})."
        ) from exc
    if not isinstance(payload, dict):
        raise WorkerRequestError("Request must be a JSON object.")
    unknown = sorted(set(payload) - {"protocol", "op", "params"})
    if unknown:
        raise WorkerRequestError(f"Unknown request field(s): {', '.join(unknown)}.")
    if payload.get("protocol") != PROTOCOL_VERSION:
        raise WorkerRequestError(
            f"Unsupported protocol version {payload.get('protocol')!r}; expected {PROTOCOL_VERSION}."
        )
    op = payload.get("op")
    if not isinstance(op, str) or op not in OPERATIONS:
        raise WorkerRequestError(f"Unknown operation {op!r}.")
    params = payload.get("params", {})
    if not isinstance(params, dict):
        raise WorkerRequestError("Request 'params' must be a JSON object.")
    extra = sorted(set(params) - OPERATIONS[op])
    if extra:
        raise WorkerRequestError(
            f"Operation {op!r} does not accept parameter(s): {', '.join(extra)}."
        )
    return op, dict(params)


def ok_response(op: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"protocol": PROTOCOL_VERSION, "ok": True, "op": op, "result": result}


def error_response(
    code: str,
    message: str,
    *,
    op: str = "unknown",
    fields: list[str] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if fields:
        body["fields"] = list(fields)
    return {"protocol": PROTOCOL_VERSION, "ok": False, "op": op, "error": body}


def parse_response(raw: bytes, expected_op: str) -> dict[str, Any]:
    """Validate a worker response envelope and return it."""

    if not raw:
        raise ProtocolViolation("Worker produced no response.")
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProtocolViolation("Worker response exceeds the size limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolViolation("Worker response is not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise ProtocolViolation("Worker response must be a JSON object.")
    if payload.get("protocol") != PROTOCOL_VERSION:
        raise ProtocolViolation("Worker response protocol version does not match.")
    if not isinstance(payload.get("ok"), bool):
        raise ProtocolViolation("Worker response is missing a boolean 'ok' field.")
    if payload.get("op") != expected_op:
        raise ProtocolViolation("Worker response operation does not match the request.")
    if payload["ok"]:
        if not isinstance(payload.get("result"), dict):
            raise ProtocolViolation("Worker success response is missing a result object.")
    else:
        error = payload.get("error")
        if not isinstance(error, dict) or not isinstance(error.get("code"), str):
            raise ProtocolViolation("Worker error response is malformed.")
        if not isinstance(error.get("message"), str):
            raise ProtocolViolation("Worker error response is missing a message.")
    return payload
