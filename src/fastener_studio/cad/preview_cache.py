"""Persistent sidecar cache for CAD-derived preview meshes.

This module is application-side and imports no CadQuery/OCP.  It reuses the
established single-flight coordinator and active-lease bookkeeping from the STEP
cache while keeping preview entries in a separate directory tree and quota.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import shutil
import struct
import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config import Settings
from ..domain.errors import ApiError
from . import protocol
from .cache import (
    KERNEL_COMPATIBILITY,
    KeyedCoordinator,
    _ACTIVE_LOCK,
    CacheBusy,
    _active_count,
    _active_count_locked,
    _mark_active,
    _release_active,
    _try_remove_inactive,
    _mark_active_locked,
)
from .client import WorkerClient
from .preview import PREVIEW_EXPORTER_REVISION, PREVIEW_SETTINGS, PreviewData, PreviewService, preview_identity

logger = logging.getLogger(__name__)

PREVIEW_CACHE_SCHEMA_VERSION = "1"
PREVIEW_MANIFEST_VERSION = "1"
PREVIEW_CACHE_DIRNAME = "previews"
PREVIEW_STAGING_PREFIX = ".staging-"
PREVIEW_CORRUPT_DIRNAME = ".corrupt"
PREVIEW_MANIFEST_NAME = "manifest.json"
PREVIEW_FILENAME = "preview.bin"
PREVIEW_MAX_MANIFEST_BYTES = 512 * 1024
PREVIEW_QUARANTINE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
PREVIEW_MAX_QUARANTINE_ENTRIES = 100
PREVIEW_NAMESPACES = ("production", "development")
PREVIEW_KEY_RE = re.compile(r"^[0-9a-f]{64}$")
_PREVIEW_HEADER = struct.Struct("<4sHHII")


class PreviewCacheError(ApiError):
    status = 503
    code = "preview_cache_error"


class PreviewCacheBusy(PreviewCacheError):
    code = "preview_cache_busy"


class PreviewCacheCapacity(PreviewCacheError):
    code = "preview_cache_capacity_exhausted"


class PreviewCacheCorrupt(PreviewCacheError):
    code = "preview_cache_corrupt"


class _InvalidPreviewEntry(Exception):
    """Internal signal that a preview entry is incomplete or corrupt."""


@dataclass(slots=True)
class PreviewCacheEntry:
    path: Path
    identity: str
    namespace: str
    manifest: Mapping[str, Any]
    data: bytes


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _parse_created_at(value: Any) -> datetime:
    if not isinstance(value, str):
        raise _InvalidPreviewEntry("missing creation timestamp")
    try:
        created = datetime.fromisoformat(value)
    except ValueError as exc:
        raise _InvalidPreviewEntry("invalid creation timestamp") from exc
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created


class PreviewCacheService:
    """Persistent, bounded, integrity-checked preview sidecar cache."""

    def __init__(self, settings: Settings, client: WorkerClient | None = None) -> None:
        self._settings = settings
        self._client = client or WorkerClient(settings)
        self.root = Path(settings.cache_root) / PREVIEW_CACHE_DIRNAME
        self._coordinator = KeyedCoordinator(settings.cache_wait_seconds)
        self._generator = PreviewService(settings, self._client)
        self._maintenance_lock = threading.Lock()
        self._publish_lock = threading.Lock()

    # -- paths -------------------------------------------------------------
    def _namespace_dir(self, namespace: str) -> Path:
        if namespace not in PREVIEW_NAMESPACES:
            raise PreviewCacheError("Invalid preview namespace.")
        return self.root / namespace

    def _entry_path(self, identity: str, namespace: str) -> Path:
        if not PREVIEW_KEY_RE.fullmatch(identity):
            raise PreviewCacheError("Invalid preview cache identity.")
        return self._namespace_dir(namespace) / identity[:2] / identity

    def _active_count(self, identity: str) -> int:
        return _active_count(self.root, identity)

    def _mark_active(self, identity: str) -> None:
        _mark_active(self.root, identity)

    def _release_active(self, identity: str) -> None:
        _release_active(self.root, identity)

    # -- manifest and entry validation ------------------------------------
    def _settings_match(self, manifest: Mapping[str, Any]) -> bool:
        expected = PREVIEW_SETTINGS
        return (
            manifest.get("format") == expected["format"]
            and manifest.get("format_version") == expected["format_version"]
            and manifest.get("linear_deflection_mm") == expected["linear_deflection_mm"]
            and manifest.get("angular_deflection_rad") == expected["angular_deflection_rad"]
            and manifest.get("crease_angle_deg") == expected["crease_angle_deg"]
            and manifest.get("exporter_compatibility") == PREVIEW_EXPORTER_REVISION
            and manifest.get("kernel_compatibility") == KERNEL_COMPATIBILITY
        )

    def _load_entry(
        self,
        entry: Path,
        identity: str,
        namespace: str,
        *,
        source_sha256: str,
        source_bytes: int,
        source_step_cache_key: str | None,
    ) -> PreviewCacheEntry:
        if entry.is_symlink() or not entry.is_dir():
            raise _InvalidPreviewEntry("entry is not a regular directory")
        manifest_path = entry / PREVIEW_MANIFEST_NAME
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise _InvalidPreviewEntry("manifest is missing or not a regular file")
        if manifest_path.stat().st_size > PREVIEW_MAX_MANIFEST_BYTES:
            raise _InvalidPreviewEntry("manifest exceeds its size limit")

        def reject_constant(value: str) -> None:
            raise ValueError(f"non-finite JSON number {value}")

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"), parse_constant=reject_constant)
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise _InvalidPreviewEntry("manifest is not valid finite JSON") from exc
        if not isinstance(manifest, dict):
            raise _InvalidPreviewEntry("manifest is not an object")
        required = {
            "manifest_version", "cache_schema_version", "preview_identity", "namespace",
            "source_sha256", "source_bytes", "source_step_cache_key", "format", "format_version",
            "linear_deflection_mm", "angular_deflection_rad", "crease_angle_deg",
            "exporter_compatibility", "kernel_compatibility", "preview", "vertex_count",
            "triangle_count", "bbox_mm", "validation", "created_at",
        }
        if required - set(manifest):
            raise _InvalidPreviewEntry("manifest is missing required fields")
        if manifest["manifest_version"] != PREVIEW_MANIFEST_VERSION:
            raise _InvalidPreviewEntry("unsupported preview manifest version")
        if manifest["cache_schema_version"] != PREVIEW_CACHE_SCHEMA_VERSION:
            raise _InvalidPreviewEntry("unsupported preview cache schema")
        if manifest["preview_identity"] != identity or manifest["namespace"] != namespace:
            raise _InvalidPreviewEntry("preview identity or namespace mismatch")
        if manifest["source_sha256"] != source_sha256:
            raise _InvalidPreviewEntry("source SHA-256 mismatch")
        if manifest["source_bytes"] != source_bytes or not _is_int(manifest["source_bytes"]):
            raise _InvalidPreviewEntry("source byte count mismatch")
        if source_step_cache_key is not None and manifest["source_step_cache_key"] != source_step_cache_key:
            raise _InvalidPreviewEntry("source STEP cache identity mismatch")
        if not self._settings_match(manifest):
            raise _InvalidPreviewEntry("preview settings/compatibility mismatch")
        _parse_created_at(manifest["created_at"])

        preview = manifest["preview"]
        if not isinstance(preview, dict) or preview.get("filename") != PREVIEW_FILENAME:
            raise _InvalidPreviewEntry("preview filename is invalid")
        size = preview.get("bytes")
        digest = preview.get("sha256")
        if not _is_int(size) or size <= 0 or size > protocol.MAX_PREVIEW_ARTIFACT_BYTES:
            raise _InvalidPreviewEntry("preview byte count is outside bounds")
        if not isinstance(digest, str) or len(digest) != 64:
            raise _InvalidPreviewEntry("preview SHA-256 is invalid")
        vertices = manifest.get("vertex_count")
        triangles = manifest.get("triangle_count")
        if not _is_int(vertices) or not (0 < vertices <= protocol.MAX_PREVIEW_VERTICES):
            raise _InvalidPreviewEntry("preview vertex count is outside bounds")
        if not _is_int(triangles) or not (0 < triangles <= protocol.MAX_PREVIEW_TRIANGLES):
            raise _InvalidPreviewEntry("preview triangle count is outside bounds")
        bbox = manifest.get("bbox_mm")
        if (
            not isinstance(bbox, list) or len(bbox) != 6
            or not all(_is_finite_number(value) for value in bbox)
        ):
            raise _InvalidPreviewEntry("preview bbox is invalid")
        validation = manifest.get("validation")
        if not isinstance(validation, dict) or validation.get("ok") is not True:
            raise _InvalidPreviewEntry("preview validation is not successful")

        preview_path = entry / PREVIEW_FILENAME
        if preview_path.is_symlink() or not preview_path.is_file():
            raise _InvalidPreviewEntry("preview file is missing or not a regular file")
        if preview_path.resolve().parent != entry.resolve():
            raise _InvalidPreviewEntry("preview file resolves outside its entry")
        actual_size = preview_path.stat().st_size
        if actual_size != size:
            raise _InvalidPreviewEntry("preview byte count mismatch")
        data = preview_path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise _InvalidPreviewEntry("preview SHA-256 mismatch")
        try:
            magic, version, flags, header_vertices, header_triangles = _PREVIEW_HEADER.unpack_from(data, 0)
        except struct.error as exc:
            raise _InvalidPreviewEntry("preview header is truncated") from exc
        if magic != b"FSPV" or version != protocol.PREVIEW_FORMAT_VERSION or flags != 0:
            raise _InvalidPreviewEntry("unsupported preview binary format")
        if header_vertices != vertices or header_triangles != triangles:
            raise _InvalidPreviewEntry("preview header counts mismatch")
        expected_size = _PREVIEW_HEADER.size + vertices * 12 + vertices * 12 + triangles * 12
        if expected_size != len(data):
            raise _InvalidPreviewEntry("preview binary layout size mismatch")
        return PreviewCacheEntry(path=entry, identity=identity, namespace=namespace, manifest=manifest, data=data)

    def _quarantine_locked(self, entry: Path, namespace: str, identity: str) -> None:
        target_root = self.root / PREVIEW_CORRUPT_DIRNAME
        try:
            target_root.mkdir(parents=True, exist_ok=True)
            target = target_root / f"{namespace}-{identity}-{uuid.uuid4().hex}"
            os.replace(entry, target)
        except OSError:
            logger.warning("Could not quarantine corrupt preview entry %s", entry)

    def _lookup(
        self,
        identity: str,
        namespace: str,
        *,
        source_sha256: str,
        source_bytes: int,
        source_step_cache_key: str | None,
        acquire: bool = True,
    ) -> PreviewCacheEntry | None:
        entry_path = self._entry_path(identity, namespace)
        with _ACTIVE_LOCK:
            if not entry_path.exists():
                return None
            try:
                entry = self._load_entry(
                    entry_path, identity, namespace,
                    source_sha256=source_sha256,
                    source_bytes=source_bytes,
                    source_step_cache_key=source_step_cache_key,
                )
            except _InvalidPreviewEntry:
                if _active_count_locked(self.root, identity) > 0:
                    raise PreviewCacheCorrupt("A preview entry is corrupt while in use.")
                self._quarantine_locked(entry_path, namespace, identity)
                return None
            if acquire:
                _mark_active_locked(self.root, identity)
            return entry

    # -- manifest/publication ---------------------------------------------
    def _manifest_payload(
        self,
        preview: PreviewData,
        *,
        identity: str,
        namespace: str,
        source_sha256: str,
        source_bytes: int,
        source_step_cache_key: str | None,
    ) -> dict[str, Any]:
        meta = preview.metadata
        return {
            "manifest_version": PREVIEW_MANIFEST_VERSION,
            "cache_schema_version": PREVIEW_CACHE_SCHEMA_VERSION,
            "preview_identity": identity,
            "namespace": namespace,
            "source_sha256": source_sha256,
            "source_bytes": int(source_bytes),
            "source_step_cache_key": source_step_cache_key,
            "format": PREVIEW_SETTINGS["format"],
            "format_version": PREVIEW_SETTINGS["format_version"],
            "linear_deflection_mm": PREVIEW_SETTINGS["linear_deflection_mm"],
            "angular_deflection_rad": PREVIEW_SETTINGS["angular_deflection_rad"],
            "crease_angle_deg": PREVIEW_SETTINGS["crease_angle_deg"],
            "exporter_compatibility": PREVIEW_EXPORTER_REVISION,
            "kernel_compatibility": KERNEL_COMPATIBILITY,
            "preview": {
                "filename": PREVIEW_FILENAME,
                "bytes": len(preview.data),
                "sha256": hashlib.sha256(preview.data).hexdigest(),
            },
            "vertex_count": int(meta.get("vertex_count", 0)),
            "triangle_count": int(meta.get("triangle_count", 0)),
            "bbox_mm": list(meta.get("bbox_mm", [])),
            "validation": meta.get("validation", {}),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def _write_preview(self, stage: Path, data: bytes) -> None:
        path = stage / PREVIEW_FILENAME
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            raise PreviewCacheError("Preview file could not be written.") from exc

    def _write_manifest(self, stage: Path, manifest: Mapping[str, Any]) -> None:
        raw = json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
        if len(raw) > PREVIEW_MAX_MANIFEST_BYTES:
            raise PreviewCacheError("Preview manifest exceeds its size limit.")
        path = stage / PREVIEW_MANIFEST_NAME
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            raise PreviewCacheError("Preview manifest could not be written.") from exc

    def _stage_dir(self, namespace: str) -> Path:
        base = self._namespace_dir(namespace)
        try:
            base.mkdir(parents=True, exist_ok=True)
            stage = base / f"{PREVIEW_STAGING_PREFIX}{uuid.uuid4().hex}"
            stage.mkdir(mode=0o700)
            return stage
        except OSError as exc:
            raise PreviewCacheError("Preview staging directory could not be created.") from exc

    def _publish(self, stage: Path, entry: Path) -> None:
        entry.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(stage, entry)
        except OSError as exc:
            if entry.exists():
                raise FileExistsError(str(entry)) from exc
            raise PreviewCacheError("Preview entry could not be published.") from exc

    # -- maintenance/quota -------------------------------------------------
    def _iter_entries(self) -> Iterator[tuple[str, str, Path]]:
        for namespace in PREVIEW_NAMESPACES:
            base = self._namespace_dir(namespace)
            if not base.is_dir() or base.is_symlink():
                continue
            try:
                shards = list(base.iterdir())
            except OSError:
                continue
            for shard in shards:
                if not shard.is_dir() or shard.is_symlink() or len(shard.name) != 2:
                    continue
                try:
                    entries = list(shard.iterdir())
                except OSError:
                    continue
                for entry in entries:
                    if entry.is_dir() and not entry.is_symlink() and PREVIEW_KEY_RE.fullmatch(entry.name):
                        yield namespace, entry.name, entry

    def _entry_bytes(self, entry: Path) -> int:
        total = 0
        for name in (PREVIEW_FILENAME, PREVIEW_MANIFEST_NAME):
            path = entry / name
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        return total

    def _cleanup_staging(self) -> None:
        cutoff = time.time() - self._settings.preview_cache_staging_max_age_seconds
        for namespace in PREVIEW_NAMESPACES:
            base = self._namespace_dir(namespace)
            if not base.is_dir():
                continue
            for child in base.glob(f"{PREVIEW_STAGING_PREFIX}*"):
                try:
                    if child.stat().st_mtime < cutoff:
                        shutil.rmtree(child, ignore_errors=True)
                except OSError:
                    continue

    def _cleanup_quarantine(self) -> None:
        root = self.root / PREVIEW_CORRUPT_DIRNAME
        if not root.is_dir() or root.is_symlink():
            return
        entries = []
        try:
            children = list(root.iterdir())
        except OSError:
            return
        for child in children:
            if not child.is_dir() or child.is_symlink():
                continue
            try:
                entries.append((child.stat().st_mtime, child))
            except OSError:
                continue
        entries.sort()
        now = time.time()
        while entries and (
            len(entries) > PREVIEW_MAX_QUARANTINE_ENTRIES
            or entries[0][0] < now - PREVIEW_QUARANTINE_MAX_AGE_SECONDS
        ):
            _mtime, child = entries.pop(0)
            shutil.rmtree(child, ignore_errors=True)

    def _maintenance(self) -> None:
        with self._maintenance_lock:
            self._cleanup_staging()
            self._cleanup_quarantine()
            if self._settings.preview_cache_retention_days <= 0:
                return
            cutoff = datetime.now(timezone.utc) - timedelta(days=self._settings.preview_cache_retention_days)
            for _namespace, identity, entry in list(self._iter_entries()):
                if self._active_count(identity) > 0:
                    continue
                try:
                    manifest = json.loads((entry / PREVIEW_MANIFEST_NAME).read_text(encoding="utf-8"))
                    created = _parse_created_at(manifest["created_at"])
                except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, _InvalidPreviewEntry):
                    continue
                if created < cutoff:
                    _try_remove_inactive(self.root, identity, entry)

    def _ensure_capacity(self) -> None:
        self._maintenance()
        entries = list(self._iter_entries())
        usage = sum(self._entry_bytes(entry) for _, _, entry in entries)
        reserve = protocol.MAX_PREVIEW_ARTIFACT_BYTES + PREVIEW_MAX_MANIFEST_BYTES
        target_entries = self._settings.preview_cache_max_entries
        target_bytes = self._settings.preview_cache_max_bytes
        if len(entries) < target_entries and usage + reserve <= target_bytes:
            return
        candidates = []
        for _namespace, identity, entry in entries:
            try:
                manifest = json.loads((entry / PREVIEW_MANIFEST_NAME).read_text(encoding="utf-8"))
                created = _parse_created_at(manifest["created_at"]).timestamp()
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, _InvalidPreviewEntry):
                created = entry.stat().st_mtime
            candidates.append((created, identity, entry, self._entry_bytes(entry)))
        candidates.sort(key=lambda item: item[0])
        for _created, identity, entry, size in candidates:
            if len(entries) < target_entries and usage + reserve <= target_bytes:
                break
            if not _try_remove_inactive(self.root, identity, entry):
                continue
            entries = [item for item in entries if item[2] != entry]
            usage -= size
        if len(entries) >= target_entries or usage + reserve > target_bytes:
            raise PreviewCacheCapacity(
                "The preview cache has no evictable capacity for a new preview.",
                details={"entries": len(entries), "bytes": usage},
            )

    def storage_report(self) -> dict[str, int]:
        entries = list(self._iter_entries())
        completed_bytes = sum(self._entry_bytes(entry) for _, _, entry in entries)
        quarantine = self.root / PREVIEW_CORRUPT_DIRNAME
        quarantine_entries = (
            [child for child in quarantine.iterdir() if child.is_dir()]
            if quarantine.is_dir() and not quarantine.is_symlink() else []
        )
        staging = []
        for namespace in PREVIEW_NAMESPACES:
            base = self._namespace_dir(namespace)
            if base.is_dir():
                staging.extend(base.glob(f"{PREVIEW_STAGING_PREFIX}*"))
        return {
            "completed_entries": len(entries),
            "completed_bytes": completed_bytes,
            "quarantine_entries": len(quarantine_entries),
            "quarantine_bytes": sum(self._entry_bytes(child) for child in quarantine_entries),
            "staging_entries": len(staging),
            "staging_bytes": sum(self._entry_bytes(child) for child in staging),
        }

    # -- public lookup/generation -----------------------------------------
    def generate(
        self,
        step_path: Path | str,
        *,
        source_sha256: str,
        source_bytes: int,
        namespace: str,
        source_step_cache_key: str | None = None,
        timeout: float | None = None,
        max_preview_bytes: int | None = None,
    ) -> PreviewData:
        identity = preview_identity(source_sha256)
        hit = self._lookup(
            identity, namespace,
            source_sha256=source_sha256, source_bytes=source_bytes,
            source_step_cache_key=source_step_cache_key, acquire=True,
        )
        if hit is not None:
            return self._make_result(hit, cache_hit=True)
        try:
            slot = self._coordinator.slot(identity)
            with slot:
                return self._generate_locked(
                    step_path, identity, namespace,
                    source_sha256=source_sha256, source_bytes=source_bytes,
                    source_step_cache_key=source_step_cache_key,
                    timeout=timeout, max_preview_bytes=max_preview_bytes,
                )
        except CacheBusy as exc:
            raise PreviewCacheBusy(
                "Timed out waiting for another request for the same preview.",
                details={"wait_seconds": self._settings.cache_wait_seconds},
            ) from exc

    def _generate_locked(
        self, step_path, identity, namespace, *, source_sha256, source_bytes,
        source_step_cache_key, timeout, max_preview_bytes,
    ) -> PreviewData:
        hit = self._lookup(
            identity, namespace,
            source_sha256=source_sha256, source_bytes=source_bytes,
            source_step_cache_key=source_step_cache_key, acquire=True,
        )
        if hit is not None:
            return self._make_result(hit, cache_hit=True)
        self._ensure_capacity()
        stage = self._stage_dir(namespace)
        try:
            preview = self._generator.generate(
                step_path,
                source_sha256=source_sha256,
                source_bytes=source_bytes,
                timeout=timeout,
                max_preview_bytes=max_preview_bytes or protocol.MAX_PREVIEW_ARTIFACT_BYTES,
            )
            if preview.identity != identity:
                raise PreviewCacheError("Preview generator returned an unexpected identity.")
            self._write_preview(stage, preview.data)
            manifest = self._manifest_payload(
                preview, identity=identity, namespace=namespace,
                source_sha256=source_sha256, source_bytes=source_bytes,
                source_step_cache_key=source_step_cache_key,
            )
            self._write_manifest(stage, manifest)
            # Validate the complete staged entry before publication.
            self._load_entry(
                stage, identity, namespace,
                source_sha256=source_sha256, source_bytes=source_bytes,
                source_step_cache_key=source_step_cache_key,
            )
            with self._publish_lock:
                self._ensure_capacity()
                entry = self._entry_path(identity, namespace)
                try:
                    self._publish(stage, entry)
                except FileExistsError:
                    try:
                        existing = self._load_entry(
                            entry, identity, namespace,
                            source_sha256=source_sha256, source_bytes=source_bytes,
                            source_step_cache_key=source_step_cache_key,
                        )
                    except _InvalidPreviewEntry:
                        if self._active_count(identity) > 0:
                            raise PreviewCacheCorrupt("A corrupt preview is currently leased.")
                        self._quarantine_locked(entry, namespace, identity)
                        self._publish(stage, entry)
                        existing = None
                    if existing is not None:
                        shutil.rmtree(stage, ignore_errors=True)
                        self._mark_active(identity)
                        return self._make_result(existing, cache_hit=False)
            self._mark_active(identity)
            try:
                result = self._load_entry(
                    entry, identity, namespace,
                    source_sha256=source_sha256, source_bytes=source_bytes,
                    source_step_cache_key=source_step_cache_key,
                )
            except Exception:
                self._release_active(identity)
                raise
            return self._make_result(result, cache_hit=False)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise

    def _make_result(self, entry: PreviewCacheEntry, *, cache_hit: bool) -> PreviewData:
        try:
            return PreviewData(
                data=entry.data,
                identity=entry.identity,
                source_sha256=str(entry.manifest["source_sha256"]),
                metadata={
                    **entry.manifest,
                    "identity": entry.identity,
                    "cache_hit": cache_hit,
                    "content_type": "application/vnd.fastener.preview-mesh",
                    "source_artifact_sha256": entry.manifest["source_sha256"],
                    "source_artifact_bytes": entry.manifest["source_bytes"],
                    "vertex_count": entry.manifest["vertex_count"],
                    "triangle_count": entry.manifest["triangle_count"],
                    "linear_deflection_mm": entry.manifest["linear_deflection_mm"],
                    "angular_deflection_rad": entry.manifest["angular_deflection_rad"],
                    "crease_angle_deg": entry.manifest["crease_angle_deg"],
                },
                cache_hit=cache_hit,
                cache_key=entry.identity,
                _release=lambda: self._release_active(entry.identity),
            )
        except Exception:
            self._release_active(entry.identity)
            raise
