"""Private, read-only download dashboard.

The dashboard is mounted at ``/admin`` by the blueprint.  The application's
DispatcherMiddleware makes the same routes available at
``/fastener-studio/admin`` on the public host without duplicating handlers.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone

from flask import Blueprint, Response, abort, current_app, jsonify, render_template, request

from ..config import Settings
from .downloads import DownloadEventStore

admin_bp = Blueprint("admin", __name__, template_folder="templates")
PROJECT = "fastener-studio"


def _settings() -> Settings:
    return current_app.extensions["fastener_studio.settings"]


def _store() -> DownloadEventStore | None:
    return current_app.extensions.get("fastener_studio.download_events")


def _authorised() -> bool:
    settings = _settings()
    if not settings.admin_enabled:
        abort(404)
    auth = request.authorization
    if auth is None or auth.type != "basic":
        return False
    username = (auth.username or "").encode("utf-8")
    password = (auth.password or "").encode("utf-8")
    configured_username = (settings.admin_username or "").encode("utf-8")
    configured_password = (settings.admin_password or "").encode("utf-8")
    from hmac import compare_digest

    return compare_digest(username, configured_username) and compare_digest(
        password, configured_password
    )


@admin_bp.before_request
def require_admin() -> Response | None:
    if not _authorised():
        return Response(
            "Admin authentication required.",
            status=401,
            mimetype="text/plain",
            headers={"WWW-Authenticate": 'Basic realm="Fastener Studio admin", charset="UTF-8"'},
        )
    return None


@admin_bp.after_request
def admin_headers(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def _range() -> tuple[str, str]:
    today = datetime.now(timezone.utc).date()
    start_text = request.args.get("start", today.isoformat())
    end_text = request.args.get("end", today.isoformat())
    try:
        start = date.fromisoformat(start_text)
        end = date.fromisoformat(end_text)
    except ValueError as exc:
        raise ValueError("start and end must be UTC dates in YYYY-MM-DD form.") from exc
    if start > end:
        raise ValueError("start must not be after end.")
    return start.isoformat(), end.isoformat()


def _project() -> str:
    project = request.args.get("project", PROJECT)
    if project != PROJECT:
        raise ValueError("The selected project is not available on this dashboard.")
    return project


def _page_number(name: str, default: int, maximum: int) -> int:
    raw = request.args.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if value < 1 or value > maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}.")
    return value


@admin_bp.get("/")
def dashboard() -> Response:
    return render_template("admin_dashboard.html", page_size=_settings().admin_page_size)


@admin_bp.get("/api/summary")
def summary() -> Response:
    try:
        start, end = _range()
        project = _project()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    store = _store()
    if store is None or not store.available:
        return jsonify(error="Event database is unavailable."), 503
    payload = store.summary(start, end)
    return jsonify(
        start=start,
        end=end,
        project=project,
        metric="Files issued",
        all_time=store.lifetime_summary(),
        **payload,
    )


@admin_bp.get("/api/events")
def events() -> Response:
    try:
        start, end = _range()
        project = _project()
        page = _page_number("page", 1, 1_000_000)
        page_size = _page_number("page_size", _settings().admin_page_size, 200)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    store = _store()
    if store is None or not store.available:
        return jsonify(error="Event database is unavailable."), 503
    payload = store.events(start, end, page=page, page_size=page_size)
    return jsonify(start=start, end=end, project=project, **payload)


@admin_bp.get("/export.csv")
def export_csv() -> Response:
    try:
        start, end = _range()
        project = _project()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    store = _store()
    if store is None or not store.available:
        return jsonify(error="Event database is unavailable."), 503
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "project",
            "occurred_at_utc",
            "dataset_id",
            "dataset_revision",
            "standard_designation",
            "diameter_mm",
            "pitch_mm",
            "nominal_length_mm",
            "thread_appearance",
            "filename",
            "bytes",
            "sha256",
        ]
    )
    for event in store.all_events(start, end):
        writer.writerow(
            [
                project,
                event["occurred_at_utc"],
                event["dataset_id"],
                event["dataset_revision"] or "",
                event["standard_designation"] or "",
                event["diameter_mm"] or "",
                event["pitch_mm"] or "",
                event["nominal_length_mm"] or "",
                event["thread_appearance"] or "",
                event["filename"],
                event["bytes"],
                event["sha256"],
            ]
        )
    filename = f"step-downloads-{start}-to-{end}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
