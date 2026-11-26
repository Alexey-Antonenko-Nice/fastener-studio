"""Flask application factory for Fastener Studio (M1.1).

The factory takes all runtime state as arguments so tests can build an
application with an isolated settings object and a stub CAD worker. This is the
pattern verified in Fin Studio, re-implemented here for an independent project.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from flask import Flask, Response, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .api import api_bp
from .cad.client import WorkerClient
from .config import Settings
from .domain.errors import ApiError, error_payload

STATIC_CONTENT_TYPES = {
    ".css": "text/css",
    ".js": "text/javascript",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
}

HTTP_ERROR_CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
    415: "unsupported_media_type",
    429: "too_many_requests",
}


def create_app(settings: Settings | None = None, worker_client: WorkerClient | None = None) -> Flask:
    """Build a Flask application.

    :param settings: runtime settings; read from the environment when omitted.
    :param worker_client: CAD worker client; a subprocess client is created when
        omitted. Tests inject a stub to keep infrastructure tests CadQuery-free.
    """

    settings = settings or Settings.from_env()
    app = Flask(__name__, static_folder=None)
    app.config.update(
        ENVIRONMENT=settings.environment,
        DEBUG=settings.debug,
        MAX_CONTENT_LENGTH=settings.max_request_bytes,
        PROPAGATE_EXCEPTIONS=False,
    )
    app.json.sort_keys = False
    app.extensions["fastener_studio.settings"] = settings
    app.extensions["fastener_studio.worker"] = worker_client or WorkerClient(settings)

    @app.before_request
    def assign_request_id() -> None:
        g.request_id = uuid.uuid4().hex[:12]

    @app.after_request
    def add_response_headers(response: Response) -> Response:
        response.headers["X-Request-Id"] = g.get("request_id", "-")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.register_blueprint(api_bp)

    @app.get("/")
    def index() -> Response:
        return send_from_directory(settings.frontend_dir, "index.html")

    @app.get("/<path:filename>")
    def frontend_asset(filename: str) -> Response:
        suffix = Path(filename).suffix.lower()
        if suffix not in STATIC_CONTENT_TYPES:
            raise ApiError("Resource not found.", code="not_found", status=404)
        return send_from_directory(
            settings.frontend_dir, filename, mimetype=STATIC_CONTENT_TYPES[suffix]
        )

    _register_error_handlers(app)
    app.logger.setLevel(logging.INFO)
    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError) -> tuple[Response, int]:
        response = jsonify(error_payload(exc))
        if exc.headers:
            response.headers.update(exc.headers)
        return response, exc.status

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException) -> tuple[Response, int]:
        status = exc.code or 500
        payload = ApiError(
            exc.description or exc.name,
            code=HTTP_ERROR_CODES.get(status, "http_error"),
            status=status,
        )
        return jsonify(error_payload(payload)), status

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception) -> tuple[Response, int]:
        app.logger.exception("Unhandled error while serving %s", request.path)
        payload = ApiError(
            "An unexpected server error occurred.",
            code="internal_error",
            status=500,
        )
        return jsonify(error_payload(payload)), 500
