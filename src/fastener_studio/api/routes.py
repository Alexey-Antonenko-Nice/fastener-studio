"""API routes: health, version and the diagnostic CAD operation."""

from __future__ import annotations

import platform

from flask import Response, current_app, jsonify, request

from .. import API_VERSION, __version__
from ..cad.client import WorkerClient, WorkerError
from ..cad.concurrency import WorkerSaturated
from ..cad.protocol import PROTOCOL_VERSION
from ..config import Settings
from ..domain.errors import ApiError
from . import api_bp

SERVICE_NAME = "fastener-studio"


def _settings() -> Settings:
    return current_app.extensions["fastener_studio.settings"]


def _worker() -> WorkerClient:
    return current_app.extensions["fastener_studio.worker"]


def _application_check() -> dict[str, str]:
    return {"status": "ok"}


@api_bp.get("/health")
def health() -> Response:
    """Cheap liveness check. Deliberately does not start a CAD process."""

    settings = _settings()
    return jsonify(
        status="ok",
        service=SERVICE_NAME,
        version=__version__,
        api_version=API_VERSION,
        environment=settings.environment,
        checks={
            "application": _application_check(),
            "cad_worker": {
                "status": "not_checked",
                "detail": "GET /api/health/cad runs one bounded worker probe.",
            },
        },
    )


@api_bp.get("/health/cad")
def health_cad() -> tuple[Response, int]:
    """Bounded CAD worker probe: app availability and CAD availability differ."""

    settings = _settings()
    try:
        runtime = _worker().ping(timeout=settings.worker_probe_timeout_seconds)
    except WorkerSaturated:
        # Saturation is a refusal, not a degraded CAD stack: return the standard
        # 503 error envelope with Retry-After instead of a health body.
        raise
    except WorkerError as exc:
        return (
            jsonify(
                status="degraded",
                service=SERVICE_NAME,
                version=__version__,
                api_version=API_VERSION,
                environment=settings.environment,
                checks={
                    "application": _application_check(),
                    "cad_worker": {
                        "status": "unavailable",
                        "code": exc.code,
                        "message": exc.message,
                    },
                },
            ),
            503,
        )
    return (
        jsonify(
            status="ok",
            service=SERVICE_NAME,
            version=__version__,
            api_version=API_VERSION,
            environment=settings.environment,
            checks={
                "application": _application_check(),
                "cad_worker": {"status": "ok", "runtime": runtime},
            },
        ),
        200,
    )


@api_bp.get("/version")
def version() -> Response:
    return jsonify(
        service=SERVICE_NAME,
        version=__version__,
        api_version=API_VERSION,
        protocol_version=PROTOCOL_VERSION,
        environment=_settings().environment,
        python=platform.python_version(),
        platform=platform.platform(),
        cad_stack="reported by GET /api/health/cad",
    )


@api_bp.post("/diagnostics/box")
def diagnostics_box() -> Response:
    """Run the deterministic diagnostic solid through the isolated CAD worker.

    This is a foundation self-check, not a product component: it takes no
    parameters, so no client input can influence the geometry or any path.
    """

    _reject_parameters()
    settings = _settings()
    result = _worker().run("diagnostic_box", timeout=settings.worker_timeout_seconds)
    return jsonify(ok=True, diagnostic=result)


def _reject_parameters() -> None:
    # cache=True keeps the body readable for the JSON parser below.
    raw = request.get_data(cache=True)
    if not raw:
        return
    if not request.is_json:
        raise ApiError(
            "This diagnostic endpoint accepts no parameters; send no body or an empty JSON object.",
            code="unsupported_media_type",
            status=415,
        )
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload:
        raise ApiError(
            "This diagnostic endpoint accepts no parameters.",
            code="invalid_request",
            status=400,
            fields=sorted(payload) if isinstance(payload, dict) else [],
        )
