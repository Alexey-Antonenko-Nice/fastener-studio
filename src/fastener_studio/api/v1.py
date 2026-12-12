"""Versioned generation and catalogue HTTP API (M1.5.4)."""
from __future__ import annotations

import math
import re
from typing import Any

from flask import Blueprint, Response, current_app, g, jsonify, request, url_for

from ..cad.cache import CacheService, cache_identity
from ..config import Settings
from ..domain.catalogue import Catalogue
from ..domain.classification import ComponentCategory, selection_category, selection_to_mapping
from ..domain.errors import ApiError, ResolutionError
from ..domain.policy import GenerationPolicy
from ..domain.resolver import resolve
from ..domain.units import format_mm
from .artifacts import ArtifactIdService
from ..cad.preview import PREVIEW_CONTENT_TYPE
from ..admin import DownloadEvent, utc_now
from .catalogue_service import (
    catalogue_payload,
    options_payload,
    selection_from_mapping,
    selection_payload,
    supported_representations,
)

v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")


def _settings() -> Settings:
    return current_app.extensions["fastener_studio.settings"]


def _catalogue() -> Catalogue:
    full = current_app.extensions["fastener_studio.catalogue"]
    return full.exposed_for(development=_settings().development_enabled)


def _cache() -> CacheService:
    return current_app.extensions["fastener_studio.cache"]


def _signer() -> ArtifactIdService:
    return current_app.extensions["fastener_studio.artifact_signer"]


def _mode() -> str:
    return "development" if _settings().development_enabled else "production"


def _json_body() -> dict[str, Any]:
    if not request.is_json:
        raise ApiError("Content-Type must be application/json.", code="unsupported_media_type", status=415)
    raw = request.get_data(cache=True)
    if len(raw) > _settings().max_request_bytes:
        raise ApiError("Request body is too large.", code="payload_too_large", status=413)
    try:
        payload = request.get_json(silent=False)
    except Exception as exc:
        raise ApiError("Request body is not valid JSON.", code="invalid_request", status=400) from exc
    if not isinstance(payload, dict):
        raise ApiError("Request body must be a JSON object.", code="invalid_request", status=400)
    if _depth(payload) > 16:
        raise ApiError("Request body is nested too deeply.", code="invalid_request", status=400)
    return payload


def _depth(value: Any, level: int = 0) -> int:
    if level > 16:
        return level
    if isinstance(value, dict):
        return max([level] + [_depth(item, level + 1) for item in value.values()])
    if isinstance(value, list):
        return max([level] + [_depth(item, level + 1) for item in value])
    return level


def _options(representation: str):
    if representation not in {"simplified", "visual"}:
        raise ApiError("Unsupported thread representation.", code="unsupported_representation", status=422, fields=["representation"])
    return {"thread_representation": representation}


def _resolve(selection):
    return resolve(
        _catalogue(),
        selection,
        require_production=not _settings().development_enabled,
        require_unique_identity=True,
    )


def _resolution_payload(resolved, selection, representation: str = "simplified") -> dict[str, Any]:
    thread = resolved.thread
    length = resolved.length
    category = selection_category(selection)
    threaded_length_um = thread.threaded_length_um if thread is not None else None
    if thread is None or category is ComponentCategory.NUT:
        threaded_status = "not_applicable"
    elif thread.coverage == "partial" and threaded_length_um is not None:
        threaded_status = "exact_nominal"
    elif thread.coverage == "full" and threaded_length_um is not None:
        threaded_status = "full_length"
    else:
        threaded_status = "not_established"
    return {
        "mode": _mode(),
        "category": category.value,
        "selection": selection_to_mapping(selection),
        "classification": dict(resolved.variant.to_dict()),
        "standard": {
            "designation": resolved.standard.designation,
            "system": resolved.standard.system,
            "number": resolved.standard.number,
            "part": resolved.standard.part,
            "edition": resolved.standard.edition,
            "form": resolved.standard.form,
            "dataset_id": resolved.standard.dataset_id,
            "dataset_revision": resolved.standard.dataset_revision,
        },
        "dimensions": {
            key: dimension.to_dict() for key, dimension in sorted(resolved.dimensions.items())
        },
        "nominal": {
            "diameter_mm": format_mm(thread.diameter_um) if thread is not None else None,
            "pitch_mm": format_mm(thread.pitch_um) if thread is not None else None,
            "length_mm": format_mm(length.nominal_um) if length is not None else None,
            "length_reference": length.reference if length is not None else None,
            "overall_length_mm": (
                format_mm(length.overall_um)
                if length is not None and length.overall_um is not None
                else None
            ),
            "overall_length_source": length.overall_source if length is not None else None,
        },
        "thread": {
            "coverage": thread.coverage if thread is not None else None,
            "nominal_threaded_length_mm": (
                format_mm(threaded_length_um) if threaded_length_um is not None else None
            ),
            "threaded_length_status": threaded_status,
        },
        "thread_coverage": thread.coverage if thread is not None else None,
        "requested_representation": representation,
        "representations": supported_representations(category),
        "coordinate_and_length_conventions": {
            "units": "mm",
            "axis": "Z",
            "origin": "upper mounting plane",
            "tip_direction": "-Z",
        },
        "production_supported": resolved.production_supported,
        "production_blockers": list(resolved.production_blockers),
        "synthetic": not resolved.production_supported,
        "warnings": list(resolved.warnings),
    }


def _artifact_identifier(selection, representation: str, result) -> str:
    return _signer().issue(
        selection_to_mapping(selection),
        representation,
        _mode(),
        result.cache_key,
        result.artifact.sha256,
        result.artifact.bytes,
    )


_HEAD_FILENAME_NAMES = {
    "hex": "HexBolt",
    "flanged_hex": "FlangedHexBolt",
    "cylindrical": "SocketHead",
    "button": "ButtonHead",
    "flanged_button": "FlangedButton",
    "countersunk": "Countersunk",
}
_NUT_FILENAME_NAMES = {
    "hex": "HexNut",
    "thin_hex": "ThinNut",
    "flanged": "FlangedNut",
}
_WASHER_FILENAME_NAMES = {
    "flat": "Washer",
    "large_flat": "LargeWasher",
}


def _filename_token(value: object) -> str:
    token = re.sub(r"[^A-Za-z0-9.-]+", "", str(value or "").strip())
    return token[:40]


def _safe_artifact_filename(selection, resolved, representation: str) -> str:
    """Build a deterministic, human-readable name without implying a standard claim."""
    category = selection_category(selection).value
    diameter = _filename_token(format_mm(selection.diameter_um))
    parts: list[str] = []
    if category == "headed_fastener":
        head = getattr(selection.head, "value", str(selection.head))
        parts.append(_HEAD_FILENAME_NAMES.get(head, "Fastener"))
        if head == "countersunk":
            parts.append(_filename_token(getattr(selection.drive, "value", selection.drive).title()))
        parts.extend((f"D{diameter}", f"L{_filename_token(format_mm(selection.length_um))}", f"P{_filename_token(format_mm(selection.pitch_um))}"))
        coverage = getattr(selection.thread_coverage, "value", str(selection.thread_coverage))
        if coverage == "partial":
            threaded = getattr(selection, "threaded_length_um", None)
            if threaded is None and resolved is not None and getattr(resolved, "thread", None) is not None:
                threaded = resolved.thread.threaded_length_um
            parts.append(f"Partial{_filename_token(format_mm(threaded))}" if threaded is not None else "Partial")
        else:
            parts.append("Full")
        if representation != "not_applicable":
            parts.append(_filename_token(representation.title()))
    elif category == "set_screw":
        point = _filename_token(getattr(selection.point, "value", selection.point).title())
        drive = _filename_token(getattr(selection.drive, "value", selection.drive).replace("_", "").title())
        parts.extend((f"SetScrew{point}{drive}", f"D{diameter}", f"L{_filename_token(format_mm(selection.length_um))}", f"P{_filename_token(format_mm(selection.pitch_um))}"))
    elif category == "nut":
        geometry = getattr(selection.geometry, "value", str(selection.geometry))
        parts.extend((_NUT_FILENAME_NAMES.get(geometry, "Nut"), f"D{diameter}", f"P{_filename_token(format_mm(selection.pitch_um))}"))
    elif category == "washer":
        geometry = getattr(selection.geometry, "value", str(selection.geometry))
        parts.append(_WASHER_FILENAME_NAMES.get(geometry, "Washer"))
        parts.append(f"D{diameter}")
    standard = getattr(resolved, "standard", None) if resolved is not None else None
    if standard is not None:
        standard_token = f"{standard.system}{standard.number}"
        if standard.part:
            standard_token += f"-{standard.part}"
        if standard.form:
            standard_token += f"-{standard.form}"
        standard_token += f"-{standard.edition}"
        parts.append(_filename_token(standard_token))
    candidate = "_".join(part for part in parts if part) + ".step"
    if len(candidate) > 120:
        candidate = candidate[:111] + ".step"
    if ".." in candidate or not _SAFE_FILENAME_RE.fullmatch(candidate):
        raise ApiError("Could not construct a safe artifact filename.", code="artifact_unavailable", status=500)
    return candidate


def _generation_payload(result, selection, requested: str, resolved=None) -> dict[str, Any]:
    manifest = result.manifest
    standard = manifest.get("standard", {})
    if resolved is not None:
        standard = {
            "designation": resolved.standard.designation,
            "system": resolved.standard.system,
            "number": resolved.standard.number,
            "part": resolved.standard.part,
            "edition": resolved.standard.edition,
            "form": resolved.standard.form,
            "dataset_id": resolved.standard.dataset_id,
            "dataset_revision": resolved.standard.dataset_revision,
        }
    measurements = manifest.get("measurements", {})
    bbox = measurements.get("bbox_mm", [])
    volume = measurements.get("volume_mm3")
    if not isinstance(bbox, list) or len(bbox) != 6 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox):
        raise ApiError("Cached geometry measurements are unavailable.", code="artifact_unavailable", status=500)
    if not isinstance(volume, (int, float)) or not math.isfinite(volume) or volume <= 0:
        raise ApiError("Cached geometry measurements are unavailable.", code="artifact_unavailable", status=500)
    artifact = result.artifact
    artifact_id = _artifact_identifier(selection, requested, result)
    filename = _safe_artifact_filename(selection, resolved, requested)
    selection_map = selection_to_mapping(selection)
    classification = {
        key: selection_map[key]
        for key in ("head", "drive", "point", "nut_geometry", "washer_geometry", "form")
        if key in selection_map
    }
    if "geometry" in selection_map:
        key = "washer_geometry" if selection_map.get("category") == "washer" else "nut_geometry"
        classification[key] = selection_map["geometry"]
    return {
        "request_id": g.get("request_id", "-"),
        "status": "cached" if result.hit else "generated",
        "mode": _mode(),
        "synthetic": _mode() == "development",
        "cache": {"hit": result.hit},
        "artifact": {
            "id": artifact_id,
            "bytes": artifact.bytes,
            "sha256": artifact.sha256,
            "filename": filename,
            "metadata_url": url_for("api_v1.artifact_metadata", artifact_id=artifact_id),
            "download_url": url_for("api_v1.artifact_download", artifact_id=artifact_id),
            "preview_url": url_for("api_v1.artifact_preview", artifact_id=artifact_id),
        },
        "standard": {
            "designation": standard.get("designation"),
            "edition": standard.get("edition"),
            "dataset_id": standard.get("dataset_id"),
            "dataset_revision": standard.get("dataset_revision"),
        },
        "classification": classification,
        "selection": selection_map,
        "requested_representation": requested,
        "actual_representation": result.actual_representation,
        "measurements": {
            "volume_mm3": float(volume),
            "bbox_mm": bbox,
        },
        "timing": {
            "lookup_ms": round(result.lookup_ms, 3),
            "generation_ms": round(result.generation_ms, 3) if result.generation_ms is not None else None,
            "publication_ms": round(result.publication_ms, 3),
        },
    }


def _artifact_context(artifact_id: str):
    payload = _signer().decode(artifact_id)
    namespace = payload["namespace"]
    if namespace != _mode():
        raise ApiError("Artifact is not available in this environment.", code="artifact_not_found", status=404)
    try:
        selection = selection_from_mapping(payload["selection"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404) from exc
    representation = str(payload["representation"])
    if representation == "not_applicable":
        representation = "simplified"
    if representation not in {"simplified", "visual"}:
        raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
    try:
        resolved = _resolve(selection)
    except ResolutionError as exc:
        # A previously issued token for a now-unexposed dataset must not be
        # reassigned or regenerated.  Hide the underlying resolution detail.
        raise ApiError(
            "Artifact selection is no longer available.",
            code="artifact_not_found",
            status=404,
        ) from exc
    options = _options(representation)
    policy = GenerationPolicy.DEVELOPMENT if namespace == "development" else GenerationPolicy.PRODUCTION
    expected_key, _expected_namespace = cache_identity(resolved, options, policy)
    if payload.get("cache_key") != expected_key:
        raise ApiError("Artifact identifier does not match the current generation identity.", code="artifact_not_found", status=404)
    result = _cache().get_cached(resolved, options, policy)
    if result is None:
        raise ApiError("Artifact is no longer available.", code="artifact_not_found", status=404)
    token_artifact = payload["artifact"]
    if (
        result.cache_key != expected_key
        or result.artifact.sha256 != token_artifact["sha256"]
        or result.artifact.bytes != token_artifact["bytes"]
    ):
        result.close()
        raise ApiError("Artifact checksum does not match the signed identifier.", code="artifact_not_found", status=404)
    return result, resolved, selection, representation


@v1_bp.get("/catalogue")
def catalogue() -> Response:
    return jsonify(catalogue_payload(_catalogue(), development=_settings().development_enabled))


@v1_bp.post("/catalogue/options")
def catalogue_options() -> Response:
    return jsonify(options_payload(_catalogue(), _json_body(), development=_settings().development_enabled))


@v1_bp.post("/resolve")
def resolve_selection() -> Response:
    selection, representation = selection_payload(_json_body())
    return jsonify(_resolution_payload(_resolve(selection), selection, representation))


@v1_bp.post("/generate")
def generate() -> Response:
    selection, representation = selection_payload(_json_body())
    resolved = _resolve(selection)
    requested_options = "simplified" if representation == "not_applicable" else representation
    result = _cache().get_or_generate(
        resolved,
        _options(requested_options),
        GenerationPolicy.DEVELOPMENT if _settings().development_enabled else GenerationPolicy.PRODUCTION,
    )
    try:
        return jsonify(_generation_payload(result, selection, representation, resolved))
    finally:
        result.close()


class _ArtifactStream:
    """Bounded response iterable whose close releases the lease even if unstarted."""

    def __init__(self, result, path) -> None:
        self._result = result
        self._path = path
        self._file = None
        self._closed = False

    def __iter__(self):
        return self

    def __next__(self):
        if self._closed:
            raise StopIteration
        try:
            if self._file is None:
                self._file = self._path.open("rb")
            chunk = self._file.read(1024 * 1024)
            if not chunk:
                self.close()
                raise StopIteration
            return chunk
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._file is not None:
                self._file.close()
        finally:
            self._result.close()


@v1_bp.get("/artifacts/<artifact_id>")
def artifact_metadata(artifact_id: str) -> Response:
    result, resolved, selection, representation = _artifact_context(artifact_id)
    try:
        return jsonify(_generation_payload(result, selection, representation, resolved))
    finally:
        result.close()


@v1_bp.get("/artifacts/<artifact_id>/preview")
def artifact_preview(artifact_id: str) -> Response:
    result, _resolved, _selection, _representation = _artifact_context(artifact_id)
    preview = None
    try:
        service = current_app.extensions["fastener_studio.preview"]
        preview = service.generate(
            result.path,
            source_sha256=result.artifact.sha256,
            source_bytes=result.artifact.bytes,
            namespace=result.namespace,
            source_step_cache_key=result.cache_key,
        )
        response = Response(preview.data, mimetype=PREVIEW_CONTENT_TYPE)
        response.headers["Content-Length"] = str(len(preview.data))
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Preview-Cache"] = "HIT" if preview.cache_hit else "MISS"
        response.headers["X-Preview-Identity"] = preview.identity
        response.headers["X-Preview-Format"] = str(preview.metadata.get("format", "indexed-mesh-v1"))
        response.headers["X-Preview-Format-Version"] = str(preview.metadata.get("format_version", 1))
        response.headers["X-Preview-Source-Sha256"] = preview.source_sha256
        response.headers["X-Preview-Vertices"] = str(preview.metadata.get("vertex_count", 0))
        response.headers["X-Preview-Triangles"] = str(preview.metadata.get("triangle_count", 0))
        response.headers["X-Preview-Linear-Deflection-Mm"] = str(preview.metadata.get("linear_deflection_mm"))
        response.headers["X-Preview-Angular-Deflection-Rad"] = str(preview.metadata.get("angular_deflection_rad"))
        response.headers["X-Preview-Crease-Angle-Deg"] = str(preview.metadata.get("crease_angle_deg"))
        return response
    finally:
        if preview is not None:
            preview.close()
        result.close()


def _record_download(result, resolved, selection, representation: str, filename: str) -> None:
    try:
        store = current_app.extensions.get("fastener_studio.download_events")
        if store is None:
            return
        thread = resolved.thread
        length = resolved.length
        event = DownloadEvent(
            occurred_at_utc=utc_now(),
            dataset_id=resolved.standard.dataset_id,
            dataset_revision=resolved.standard.dataset_revision,
            standard_designation=resolved.standard.designation,
            diameter_mm=format_mm(thread.diameter_um) if thread is not None else None,
            pitch_mm=format_mm(thread.pitch_um) if thread is not None else None,
            nominal_length_mm=format_mm(length.nominal_um) if length is not None else None,
            thread_appearance=getattr(result, "actual_representation", representation),
            filename=filename,
            bytes=result.artifact.bytes,
            sha256=result.artifact.sha256,
        )
        store.record(event)
    except Exception:
        # A dashboard/history failure must never turn a valid download into an error.
        current_app.logger.exception("Could not record STEP download event")


@v1_bp.get("/artifacts/<artifact_id>/download")
def artifact_download(artifact_id: str) -> Response:
    result, resolved, selection, representation = _artifact_context(artifact_id)
    path = result.path
    filename = _safe_artifact_filename(selection, resolved, representation)
    size = result.artifact.bytes

    stream = _ArtifactStream(result, path)
    try:
        if request.method == "HEAD":
            result.close()
            response = Response(b"", mimetype="application/step")
        else:
            response = Response(stream, mimetype="application/step")
        response.headers["Content-Length"] = str(size)
        response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.headers["Cache-Control"] = "private, no-store"
        if (
            request.method == "GET"
            and response.status_code == 200
            and request.headers.get("Range") is None
        ):
            _record_download(result, resolved, selection, representation, filename)
        return response
    except Exception:
        result.close()
        raise
