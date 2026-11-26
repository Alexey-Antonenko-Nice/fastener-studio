"""Structured error contract shared by the HTTP API and the CAD worker.

Every refusal the application produces is serialised as::

    {"error": {"code": "not_found", "message": "...", "fields": [...], "details": {...}}}

``fields`` and ``details`` are optional. Codes are stable identifiers; messages
are human-readable and safe to display. Internal exception text is never
returned to clients.
"""

from __future__ import annotations

from typing import Any

DEFAULT_STATUS = 400


class ApiError(Exception):
    """An expected, client-facing failure."""

    status: int = DEFAULT_STATUS
    code: str = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status: int | None = None,
        fields: list[str] | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status is not None:
            self.status = status
        self.fields = list(fields) if fields else []
        self.details = dict(details) if details else {}
        #: Extra response headers (for example ``Retry-After``); never serialised into the body.
        self.headers = dict(headers) if headers else {}

    def to_payload(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.fields:
            body["fields"] = self.fields
        if self.details:
            body["details"] = self.details
        return {"error": body}


def error_payload(exc: ApiError) -> dict[str, Any]:
    """Serialise an :class:`ApiError` into the wire envelope."""

    return exc.to_payload()
