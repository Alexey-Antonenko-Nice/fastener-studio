"""Flask application factory for Fastener Studio (M1.1).

The factory takes all runtime state as arguments so tests can build an
application with an isolated settings object and a stub CAD worker. This is the
pattern verified in Fin Studio, re-implemented here for an independent project.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from flask import Flask, Response, g, jsonify, redirect, request, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from .api import api_bp
from .api.artifacts import ArtifactIdService
from .api.v1 import v1_bp
from .admin import DownloadEventStore, admin_bp
from .cad.cache import CacheService
from .cad.client import WorkerClient
from .cad.preview_cache import PreviewCacheService
from .config import Settings
from .domain.catalogue import Catalogue, load_catalogue
from .domain.errors import ApiError, DomainError, error_payload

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


def create_app(settings: Settings | None = None, worker_client: WorkerClient | None = None, cache_service: CacheService | None = None) -> Flask:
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
    worker = worker_client or WorkerClient(settings)
    app.extensions["fastener_studio.worker"] = worker
    catalogue = (
        load_catalogue(settings.catalogue_dir)
        if settings.catalogue_dir.is_dir()
        else Catalogue(())
    )
    app.extensions["fastener_studio.catalogue"] = catalogue
    app.extensions["fastener_studio.cache"] = cache_service or CacheService(settings, worker)
    app.extensions["fastener_studio.preview"] = PreviewCacheService(settings, worker)
    app.extensions["fastener_studio.artifact_signer"] = ArtifactIdService(
        settings.artifact_id_secret, settings.artifact_id_ttl_seconds
    )
    event_store = None
    if settings.download_recording_enabled:
        event_store = DownloadEventStore(settings.download_events_dir, logger=app.logger)
    app.extensions["fastener_studio.download_events"] = event_store

    @app.before_request
    def assign_request_id() -> Response | None:
        g.request_id = uuid.uuid4().hex[:12]
        # Fin Studio owns /admin.  The public Fastener mount keeps its admin
        # blueprint at /admin internally, but that path must not be reachable
        # through the unprefixed root of the same WSGI app.
        if (
            settings.url_prefix
            and request.script_root != settings.url_prefix
            and (request.path == "/admin" or request.path.startswith("/admin/"))
        ):
            raise ApiError("Resource not found.", code="not_found", status=404)
        if settings.url_prefix and request.script_root == settings.url_prefix and not request.environ["PATH_INFO"]:
            query = request.query_string.decode("latin-1")
            return redirect(f"{request.script_root}/" + (f"?{query}" if query else ""), code=308)
        return None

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
    app.register_blueprint(v1_bp)
    # Fin Studio owns /admin. Fastener Studio exposes its dashboard only at
    # /fastener-studio/admin (or <FS_URL_PREFIX>/admin on the public mount).
    admin_prefix = "/admin" if settings.url_prefix else "/fastener-studio/admin"
    app.register_blueprint(admin_bp, url_prefix=admin_prefix)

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
    if settings.url_prefix:
        app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {settings.url_prefix: app.wsgi_app})
    app.logger.setLevel(logging.INFO)
    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError) -> tuple[Response, int]:
        response = jsonify(error_payload(exc))
        if exc.headers:
            response.headers.update(exc.headers)
        return response, exc.status

    @app.errorhandler(DomainError)
    def handle_domain_error(exc: DomainError) -> tuple[Response, int]:
        status = 422
        if exc.code in {"no_matching_dataset", "standard_not_available"}:
            status = 404
        elif exc.code == "ambiguous_standard":
            status = 409
        elif exc.code == "dataset_not_production_eligible":
            status = 403
        elif exc.code in {"resolution_failed", "missing_modelling_decision"}:
            status = 422
        payload = ApiError(
            exc.message,
            code=exc.code,
            status=status,
            fields=[exc.field] if exc.field else None,
            details=exc.details,
        )
        return jsonify(error_payload(payload)), status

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
