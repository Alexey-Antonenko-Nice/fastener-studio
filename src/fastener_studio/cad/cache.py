"""Persistent, bounded STEP artifact cache around the isolated CAD worker.

This module lives on the application side of the CAD boundary. It imports no
CadQuery/OCP code; generation is performed only by :class:`WorkerClient`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from importlib import metadata as importlib_metadata
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config import Settings
from ..domain.errors import ApiError, DatasetNotProductionEligible
from ..domain.resolved import ResolvedFastener
from ..domain.policy import GenerationPolicy
from . import protocol
from .client import WorkerClient

logger = logging.getLogger(__name__)

CACHE_KEY_SCHEMA_VERSION = "1"
CACHE_SCHEMA_VERSION = "1"
CACHE_MANIFEST_VERSION = "1"
GENERATOR_COMPATIBILITY_REVISION = "geometry-m1.5.3-v1"
EXPORTER_COMPATIBILITY_REVISION = "ocp-7.9.3.1-step-v1"
def _installed_version(name: str) -> str:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


KERNEL_COMPATIBILITY = (
    f"cadquery-{_installed_version('cadquery')}/ocp-{_installed_version('cadquery-ocp')}"
)
MAX_MANIFEST_BYTES = 512 * 1024
STAGING_PREFIX = ".staging-"
CORRUPT_DIRNAME = ".corrupt"
STAGING_MAX_AGE_SECONDS = 60 * 60
QUARANTINE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
MAX_QUARANTINE_ENTRIES = 100
_KEY_RE = re.compile(r"^[0-9a-f]{64}$")


class CacheError(ApiError):
    status = 503
    code = "artifact_cache_error"


class InvalidCachePolicy(CacheError):
    status = 400
    code = "invalid_generation_policy"


class CacheBusy(CacheError):
    code = "artifact_cache_busy"


class CacheCapacityError(CacheError):
    code = "artifact_cache_capacity_exhausted"


class CacheStorageError(CacheError):
    code = "artifact_cache_storage_failure"


class _InvalidEntry(Exception):
    """Internal signal for a corrupt/incomplete cache entry."""


@dataclass(frozen=True, slots=True)
class ArtifactReference:
    cache_key: str
    filename: str
    bytes: int
    sha256: str


@dataclass(slots=True)
class ArtifactResult:
    cache_key: str
    namespace: str
    hit: bool
    artifact: ArtifactReference
    path: Path
    resolved_identity: Mapping[str, Any]
    dataset_id: str
    dataset_revision: str
    standard_designation: str
    requested_representation: str
    actual_representation: str
    manifest: Mapping[str, Any]
    lookup_ms: float
    generation_ms: float | None
    publication_ms: float = 0.0

    _service: "CacheService" = field(repr=False, default=None)
    _released: bool = field(default=False, repr=False)

    def close(self) -> None:
        if not self._released and self._service is not None:
            self._service._release_active(self.cache_key)
            self._released = True

    def __enter__(self) -> "ArtifactResult":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def _normalise_policy(policy: GenerationPolicy | str) -> GenerationPolicy:
    try:
        return policy if isinstance(policy, GenerationPolicy) else GenerationPolicy(policy)
    except (TypeError, ValueError) as exc:
        raise InvalidCachePolicy(
            "Unknown generation policy for the artifact cache.",
            details={"policy": str(policy)},
        ) from exc


@dataclass(frozen=True, slots=True)
class _CacheOptions:
    thread_representation: str


def _normalise_options(options: Any) -> _CacheOptions:
    if options is None:
        return _CacheOptions("simplified")
    if isinstance(options, Mapping):
        unknown = set(options) - {"thread_representation"}
        if unknown:
            raise InvalidCachePolicy("Invalid geometry options for the artifact cache.")
        representation = options.get("thread_representation", "simplified")
    else:
        representation = getattr(options, "thread_representation", None)
        if isinstance(representation, str):
            pass
        elif hasattr(representation, "value"):
            representation = representation.value
        else:
            raise InvalidCachePolicy("Geometry options must expose thread_representation.")
    if hasattr(representation, "value"):
        representation = representation.value
    if not isinstance(representation, str) or representation not in {"simplified", "visual"}:
        raise InvalidCachePolicy("Unsupported thread representation for the artifact cache.")
    return _CacheOptions(str(representation))


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def _input_identity(resolved: ResolvedFastener, options: _CacheOptions) -> dict[str, Any]:
    dimensions = {
        key: {
            "kind": value.kind,
            "value_um": value.value_um,
            "value_mdeg": value.value_mdeg,
            "source": value.source,
            "modelling": value.modelling,
        }
        for key, value in resolved.dimensions.items()
    }
    return {
        "classification": {
            "category": resolved.category.value,
            "variant": dict(resolved.variant.to_dict()),
        },
        "dimensions": dimensions,
        "thread": resolved.thread.to_dict() if resolved.thread is not None else None,
        "length": resolved.length.to_dict() if resolved.length is not None else None,
        "provenance": resolved.provenance.to_dict(),
        "production_supported": resolved.production_supported,
        "requested_representation": options.thread_representation,
    }


def cache_identity(
    resolved: ResolvedFastener,
    options: Any = None,
    trusted_policy: GenerationPolicy | str = GenerationPolicy.PRODUCTION,
    *,
    generator_compatibility: str = GENERATOR_COMPATIBILITY_REVISION,
    exporter_compatibility: str = EXPORTER_COMPATIBILITY_REVISION,
    kernel_compatibility: str = KERNEL_COMPATIBILITY,
) -> tuple[str, str]:
    """Return ``(cache_key, namespace)`` for generation-equivalent inputs.

    Volatile request data (request IDs, timestamps, paths, timings) is not part
    of the identity. The namespace is encoded both in the hashed payload and in
    the returned value.
    """

    policy = _normalise_policy(trusted_policy)
    opts = _normalise_options(options)
    dimensions = {
        key: {
            "kind": value.kind,
            "value_um": value.value_um,
            "value_mdeg": value.value_mdeg,
            "source": value.source,
            "modelling": value.modelling,
        }
        for key, value in resolved.dimensions.items()
    }
    payload = {
        "cache_key_schema": CACHE_KEY_SCHEMA_VERSION,
        "namespace": policy.value,
        "standard": {
            "system": resolved.standard.system,
            "number": resolved.standard.number,
            "part": resolved.standard.part,
            "edition": resolved.standard.edition,
            "form": resolved.standard.form,
            "dataset_id": resolved.standard.dataset_id,
            "schema_version": resolved.standard.schema_version,
            "dataset_revision": resolved.standard.dataset_revision,
        },
        "classification": {
            "category": resolved.category.value,
            "variant": dict(resolved.variant.to_dict()),
        },
        # The explicit exact threaded length is request criteria, not geometry:
        # a uniquely resolvable omitted-partial request has the same resolved
        # thread and dimensions. Keep the resolved thread/length/standard fields
        # as the identity-bearing values, while preserving the raw selection in
        # signed artifact tokens.
        "selection": {
            key: value
            for key, value in resolved.selection.items()
            if key != "threaded_length_um"
        },
        "dimensions": dimensions,
        "thread": resolved.thread.to_dict() if resolved.thread is not None else None,
        "length": resolved.length.to_dict() if resolved.length is not None else None,
        "provenance": resolved.provenance.to_dict(),
        "options": {"thread_representation": opts.thread_representation},
        "generator_compatibility": generator_compatibility,
        "exporter_compatibility": exporter_compatibility,
        "kernel_compatibility": kernel_compatibility,
    }
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest(), policy.value


class _KeyedCoordinator:
    """Bounded lock striping: exact-key single-flight in one process.

    A fixed-sized stripe array avoids an unbounded lock registry. Different
    keys can hash to the same stripe and briefly serialize; the WorkerGate still
    governs actual worker concurrency.
    """

    def __init__(self, wait_seconds: float, stripes: int = 128) -> None:
        self._wait_seconds = float(wait_seconds)
        self._locks = [threading.Lock() for _ in range(stripes)]

    @contextmanager
    def slot(self, key: str) -> Iterator[None]:
        lock = self._locks[int(key[:8], 16) % len(self._locks)]
        if not lock.acquire(timeout=self._wait_seconds):
            raise CacheBusy(
                "Timed out waiting for another request for the same artifact.",
                details={"wait_seconds": self._wait_seconds},
            )
        try:
            yield
        finally:
            lock.release()


_COORDINATOR_LOCK = threading.Lock()
_ROOT_COORDINATORS: dict[str, _KeyedCoordinator] = {}
_ACTIVE_LOCK = threading.Lock()
_ACTIVE_COUNTS: dict[tuple[str, str], int] = {}


def _process_coordinator(root: Path, wait_seconds: float) -> _KeyedCoordinator:
    key = str(root.resolve())
    with _COORDINATOR_LOCK:
        coordinator = _ROOT_COORDINATORS.get(key)
        if coordinator is None:
            coordinator = _KeyedCoordinator(wait_seconds)
            _ROOT_COORDINATORS[key] = coordinator
        return coordinator


def _active_count(root: Path, key: str) -> int:
    with _ACTIVE_LOCK:
        return _ACTIVE_COUNTS.get((str(root.resolve()), key), 0)


def _active_count_locked(root: Path, key: str) -> int:
    return _ACTIVE_COUNTS.get((str(root.resolve()), key), 0)


def _mark_active(root: Path, key: str) -> None:
    with _ACTIVE_LOCK:
        _mark_active_locked(root, key)


def _release_active(root: Path, key: str) -> None:
    with _ACTIVE_LOCK:
        _release_active_locked(root, key)


def _release_active_locked(root: Path, key: str) -> None:
    pair = (str(root.resolve()), key)
    count = _ACTIVE_COUNTS.get(pair, 0)
    if count <= 0:
        raise RuntimeError("artifact cache released more times than acquired")
    if count == 1:
        _ACTIVE_COUNTS.pop(pair, None)
    else:
        _ACTIVE_COUNTS[pair] = count - 1


def _mark_active_locked(root: Path, key: str) -> None:
    pair = (str(root.resolve()), key)
    _ACTIVE_COUNTS[pair] = _ACTIVE_COUNTS.get(pair, 0) + 1


def _try_remove_inactive(root: Path, key: str, entry: Path) -> bool:
    """Remove an entry only while holding the lease/eviction lock."""

    with _ACTIVE_LOCK:
        pair = (str(root.resolve()), key)
        if _ACTIVE_COUNTS.get(pair, 0) > 0:
            return False
        try:
            shutil.rmtree(entry)
            return True
        except OSError:
            return False


_PUBLISH_LOCK = threading.Lock()


KeyedCoordinator = _KeyedCoordinator


class CacheService:
    """Bounded persistent cache for individual generated STEP artifacts."""

    def __init__(self, settings: Settings, client: WorkerClient | None = None) -> None:
        self._settings = settings
        self._client = client or WorkerClient(settings)
        self.root = Path(settings.cache_root)
        self._coordinator = _process_coordinator(self.root, settings.cache_wait_seconds)
        self._maintenance_lock = threading.Lock()

    def _namespace_dir(self, namespace: str) -> Path:
        return self.root / namespace

    def _entry_path(self, key: str, namespace: str) -> Path:
        if not _KEY_RE.fullmatch(key):
            raise CacheStorageError("Invalid cache key.")
        return self._namespace_dir(namespace) / key[:2] / key

    def _active_count(self, key: str) -> int:
        return _active_count(self.root, key)

    def _mark_active(self, key: str) -> None:
        _mark_active(self.root, key)

    def _release_active(self, key: str) -> None:
        _release_active(self.root, key)

    def _manifest_payload(
        self,
        resolved: ResolvedFastener,
        options: _CacheOptions,
        key: str,
        namespace: str,
        generated: Mapping[str, Any],
    ) -> dict[str, Any]:
        artifact = generated.get("artifact")
        if not isinstance(artifact, Mapping):
            raise CacheStorageError("Generated artifact metadata is unavailable.")
        return {
            "manifest_version": CACHE_MANIFEST_VERSION,
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "cache_key": key,
            "namespace": namespace,
            "standard": {
                "designation": resolved.standard.designation,
                "system": resolved.standard.system,
                "number": resolved.standard.number,
                "part": resolved.standard.part,
                "edition": resolved.standard.edition,
                "form": resolved.standard.form,
            },
            "dataset_id": resolved.standard.dataset_id,
            "dataset_revision": resolved.standard.dataset_revision,
            "provenance": resolved.provenance.to_dict(),
            "production_supported": resolved.production_supported,
            "input_identity": _input_identity(resolved, options),
            "generator_compatibility": GENERATOR_COMPATIBILITY_REVISION,
            "exporter_compatibility": EXPORTER_COMPATIBILITY_REVISION,
            "kernel_compatibility": KERNEL_COMPATIBILITY,
            "requested_representation": options.thread_representation,
            "actual_representation": generated.get("actual_representation", "unknown"),
            "resolved_identity": generated.get("resolved_identity", {}),
            "geometry_metadata": generated.get("geometry_metadata", {}),
            "measurements": generated.get("measurements", {}),
            "validation": generated.get("validation", {}),
            "artifact": {
                "filename": "artifact.step",
                "bytes": artifact.get("bytes"),
                "sha256": artifact.get("sha256"),
            },
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def _load_manifest(
        self,
        entry: Path,
        key: str,
        namespace: str,
        resolved: ResolvedFastener,
        options: _CacheOptions,
    ) -> Mapping[str, Any]:
        if entry.is_symlink() or not entry.is_dir():
            raise _InvalidEntry("entry is not a regular directory")
        manifest_path = entry / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise _InvalidEntry("manifest is missing or not a regular file")
        if manifest_path.stat().st_size > MAX_MANIFEST_BYTES:
            raise _InvalidEntry("manifest exceeds the size limit")
        def reject_constant(value: str) -> None:
            raise ValueError(f"non-finite JSON number {value}")

        try:
            manifest = json.loads(
                manifest_path.read_text(encoding="utf-8"),
                parse_constant=reject_constant,
            )
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise _InvalidEntry("manifest is not valid finite JSON") from exc
        if not isinstance(manifest, dict):
            raise _InvalidEntry("manifest is not an object")
        required = {
            "manifest_version",
            "cache_schema_version",
            "cache_key",
            "namespace",
            "standard",
            "dataset_id",
            "dataset_revision",
            "input_identity",
            "generator_compatibility",
            "exporter_compatibility",
            "kernel_compatibility",
            "requested_representation",
            "actual_representation",
            "artifact",
            "created_at",
        }
        if required - set(manifest):
            raise _InvalidEntry("manifest is missing required fields")
        if manifest["manifest_version"] != CACHE_MANIFEST_VERSION:
            raise _InvalidEntry("unsupported manifest version")
        if manifest["cache_schema_version"] != CACHE_SCHEMA_VERSION:
            raise _InvalidEntry("unsupported cache schema version")
        if manifest["cache_key"] != key or manifest["namespace"] != namespace:
            raise _InvalidEntry("manifest identity mismatch")
        if manifest["generator_compatibility"] != GENERATOR_COMPATIBILITY_REVISION:
            raise _InvalidEntry("generator compatibility mismatch")
        if manifest["exporter_compatibility"] != EXPORTER_COMPATIBILITY_REVISION:
            raise _InvalidEntry("exporter compatibility mismatch")
        if manifest["kernel_compatibility"] != KERNEL_COMPATIBILITY:
            raise _InvalidEntry("kernel compatibility mismatch")
        if manifest["requested_representation"] != options.thread_representation:
            raise _InvalidEntry("requested representation mismatch")
        if not isinstance(manifest["standard"], dict):
            raise _InvalidEntry("invalid standard metadata")
        if manifest["standard"].get("designation") != resolved.standard.designation:
            raise _InvalidEntry("standard designation mismatch")
        if manifest["dataset_id"] != resolved.standard.dataset_id:
            raise _InvalidEntry("dataset identity mismatch")
        if manifest["dataset_revision"] != resolved.standard.dataset_revision:
            raise _InvalidEntry("dataset revision mismatch")
        if manifest["input_identity"] != _input_identity(resolved, options):
            raise _InvalidEntry("canonical input identity mismatch")
        artifact = manifest["artifact"]
        if not isinstance(artifact, dict) or artifact.get("filename") != "artifact.step":
            raise _InvalidEntry("invalid artifact metadata")
        artifact_path = entry / "artifact.step"
        if artifact_path.is_symlink() or not artifact_path.is_file():
            raise _InvalidEntry("artifact is missing or not a regular file")
        if artifact_path.resolve().parent != entry.resolve():
            raise _InvalidEntry("artifact resolves outside its entry")
        size = artifact.get("bytes")
        digest = artifact.get("sha256")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise _InvalidEntry("invalid artifact size")
        if size > protocol.MAX_STEP_ARTIFACT_BYTES:
            raise _InvalidEntry("artifact exceeds the accepted size limit")
        if not isinstance(digest, str) or len(digest) != 64:
            raise _InvalidEntry("invalid artifact digest")
        actual_size = artifact_path.stat().st_size
        if actual_size != size:
            raise _InvalidEntry("artifact size mismatch")
        actual_digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        if actual_digest != digest:
            raise _InvalidEntry("artifact digest mismatch")
        return manifest

    def _quarantine_locked(self, entry: Path, namespace: str, key: str) -> None:
        target_root = self.root / CORRUPT_DIRNAME
        try:
            target_root.mkdir(parents=True, exist_ok=True)
            target = target_root / f"{namespace}-{key}-{uuid.uuid4().hex}"
            os.replace(entry, target)
        except OSError:
            logger.warning("Could not quarantine corrupt cache entry %s", entry)

    def _quarantine(self, entry: Path, namespace: str, key: str) -> None:
        with _ACTIVE_LOCK:
            if _ACTIVE_COUNTS.get((str(self.root.resolve()), key), 0) > 0:
                return
            self._quarantine_locked(entry, namespace, key)

    def _lookup(
        self,
        key: str,
        namespace: str,
        resolved: ResolvedFastener,
        options: _CacheOptions,
        *,
        acquire: bool = False,
    ) -> tuple[Mapping[str, Any], Path] | None:
        entry = self._entry_path(key, namespace)
        # Hold the lease/eviction lock across verification, quarantine decision
        # and lease acquisition. Eviction uses the same lock.
        with _ACTIVE_LOCK:
            if not entry.exists():
                return None
            try:
                manifest = self._load_manifest(entry, key, namespace, resolved, options)
            except _InvalidEntry:
                pair = (str(self.root.resolve()), key)
                if _ACTIVE_COUNTS.get(pair, 0) == 0:
                    self._quarantine_locked(entry, namespace, key)
                return None
            if acquire:
                _mark_active_locked(self.root, key)
            return manifest, entry / "artifact.step"

    def _result_from_entry(
        self,
        key: str,
        namespace: str,
        manifest: Mapping[str, Any],
        entry: Path,
        *,
        hit: bool,
        lookup_ms: float,
        generation_ms: float | None,
        publication_ms: float = 0.0,
        lease_acquired: bool = False,
    ) -> ArtifactResult:
        artifact = manifest["artifact"]
        if not lease_acquired:
            self._mark_active(key)
        try:
            return ArtifactResult(
                cache_key=key,
                namespace=namespace,
                hit=hit,
                artifact=ArtifactReference(
                    cache_key=key,
                    filename="artifact.step",
                    bytes=int(artifact["bytes"]),
                    sha256=str(artifact["sha256"]),
                ),
                path=entry / "artifact.step",
                resolved_identity=manifest.get("resolved_identity", {}),
                dataset_id=str(manifest["dataset_id"]),
                dataset_revision=str(manifest["dataset_revision"]),
                standard_designation=str(manifest["standard"].get("designation", "")),
                requested_representation=str(manifest["requested_representation"]),
                actual_representation=str(manifest["actual_representation"]),
                manifest=manifest,
                lookup_ms=lookup_ms,
                generation_ms=generation_ms,
                publication_ms=publication_ms,
                _service=self,
            )
        except Exception:
            self._release_active(key)
            raise

    def _write_manifest(self, stage: Path, manifest: Mapping[str, Any]) -> None:
        raw = json.dumps(
            manifest, sort_keys=True, indent=2, allow_nan=False
        ).encode("utf-8") + b"\n"
        if len(raw) > MAX_MANIFEST_BYTES:
            raise CacheStorageError("Artifact manifest exceeds the size limit.")
        path = stage / "manifest.json"
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            raise CacheStorageError("Artifact manifest could not be written.") from exc

    def _staging_dir(self, namespace: str) -> Path:
        base = self._namespace_dir(namespace)
        try:
            base.mkdir(parents=True, exist_ok=True)
            stage = base / f"{STAGING_PREFIX}{uuid.uuid4().hex}"
            stage.mkdir(mode=0o700)
            return stage
        except OSError as exc:
            raise CacheStorageError("Artifact staging directory could not be created.") from exc

    def _publish(self, stage: Path, entry: Path) -> None:
        entry.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(stage, entry)
        except OSError as exc:
            if entry.exists():
                raise FileExistsError(str(entry)) from exc
            raise CacheStorageError("Artifact entry could not be published.") from exc

    def _iter_entries(self) -> Iterator[tuple[str, str, Path]]:
        for namespace in ("production", "development"):
            base = self._namespace_dir(namespace)
            if not base.is_dir():
                continue
            for shard in base.iterdir():
                if not shard.is_dir() or shard.is_symlink() or len(shard.name) != 2:
                    continue
                for entry in shard.iterdir():
                    if (
                        entry.is_dir()
                        and not entry.is_symlink()
                        and _KEY_RE.fullmatch(entry.name)
                    ):
                        yield namespace, entry.name, entry

    def _entry_bytes(self, entry: Path) -> int:
        total = 0
        for name in ("artifact.step", "manifest.json"):
            path = entry / name
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        return total

    def _cleanup_staging(self) -> None:
        cutoff = time.time() - STAGING_MAX_AGE_SECONDS
        for namespace in ("production", "development"):
            base = self._namespace_dir(namespace)
            if not base.is_dir():
                continue
            for child in base.glob(f"{STAGING_PREFIX}*"):
                try:
                    if child.stat().st_mtime < cutoff:
                        shutil.rmtree(child, ignore_errors=True)
                except OSError:
                    continue

    def _cleanup_quarantine(self) -> None:
        root = self.root / CORRUPT_DIRNAME
        if not root.is_dir() or root.is_symlink():
            return
        entries = []
        for child in root.iterdir():
            if not child.is_dir() or child.is_symlink():
                continue
            try:
                entries.append((child.stat().st_mtime, child))
            except OSError:
                continue
        entries.sort()
        now = time.time()
        while entries and (
            len(entries) > MAX_QUARANTINE_ENTRIES
            or entries[0][0] < now - QUARANTINE_MAX_AGE_SECONDS
        ):
            _mtime, child = entries.pop(0)
            shutil.rmtree(child, ignore_errors=True)

    def storage_report(self) -> dict[str, int]:
        """Report completed logical usage separately from physical side areas."""

        entries = list(self._iter_entries())
        completed_bytes = sum(self._entry_bytes(entry) for _, _, entry in entries)
        quarantine = self.root / CORRUPT_DIRNAME
        quarantine_entries = (
            [child for child in quarantine.iterdir() if child.is_dir()]
            if quarantine.is_dir() and not quarantine.is_symlink()
            else []
        )
        quarantine_bytes = sum(self._entry_bytes(child) for child in quarantine_entries)
        staging: list[Path] = []
        for namespace in ("production", "development"):
            base = self._namespace_dir(namespace)
            if base.is_dir():
                staging.extend(base.glob(f"{STAGING_PREFIX}*"))
        staging_bytes = sum(self._entry_bytes(child) for child in staging)
        return {
            "completed_entries": len(entries),
            "completed_bytes": completed_bytes,
            "quarantine_entries": len(quarantine_entries),
            "quarantine_bytes": quarantine_bytes,
            "staging_entries": len(staging),
            "staging_bytes": staging_bytes,
        }

    def _maintenance(self) -> None:
        with self._maintenance_lock:
            self._cleanup_staging()
            self._cleanup_quarantine()
            if self._settings.cache_retention_days <= 0:
                return
            cutoff = datetime.now(timezone.utc) - timedelta(
                days=self._settings.cache_retention_days
            )
            for _namespace, key, entry in list(self._iter_entries()):
                if self._active_count(key) > 0:
                    continue
                try:
                    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
                    created = datetime.fromisoformat(str(manifest["created_at"]))
                except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                    continue
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if created < cutoff:
                    _try_remove_inactive(self.root, key, entry)

    def _ensure_capacity(self) -> None:
        self._maintenance()
        entries = list(self._iter_entries())
        usage = sum(self._entry_bytes(entry) for _, _, entry in entries)
        reserve = protocol.MAX_STEP_ARTIFACT_BYTES + MAX_MANIFEST_BYTES
        target_entries = self._settings.cache_max_entries
        target_bytes = self._settings.cache_max_bytes
        if len(entries) < target_entries and usage + reserve <= target_bytes:
            return
        candidates = []
        for _namespace, key, entry in entries:
            try:
                mtime = entry.stat().st_mtime
            except OSError:
                continue
            candidates.append((key, mtime, entry, self._entry_bytes(entry)))
        candidates.sort(key=lambda item: item[1])
        for key, _mtime, entry, size in candidates:
            if len(entries) < target_entries and usage + reserve <= target_bytes:
                break
            if not _try_remove_inactive(self.root, key, entry):
                continue
            entries = [item for item in entries if item[2] != entry]
            usage -= size
        if len(entries) >= target_entries or usage + reserve > target_bytes:
            raise CacheCapacityError(
                "The artifact cache has no evictable capacity for a new entry.",
                details={"entries": len(entries), "bytes": usage},
            )

    def get_cached(
        self,
        resolved: ResolvedFastener,
        options: Any = None,
        trusted_policy: GenerationPolicy | str = GenerationPolicy.PRODUCTION,
    ) -> ArtifactResult | None:
        """Return a verified cached artifact without generating or retrying."""

        policy = _normalise_policy(trusted_policy)
        opts = _normalise_options(options)
        if policy is GenerationPolicy.PRODUCTION and not resolved.production_supported:
            raise DatasetNotProductionEligible(
                "Production generation rejected a dataset that is not production eligible.",
                field="production_supported",
                dataset_id=resolved.standard.dataset_id,
                details={"blockers": list(resolved.production_blockers)},
            )
        key, namespace = cache_identity(resolved, opts, policy)
        self._maintenance()
        found = self._lookup(key, namespace, resolved, opts, acquire=True)
        if found is None:
            return None
        manifest, artifact_path = found
        return self._result_from_entry(
            key, namespace, manifest, artifact_path.parent,
            hit=True, lookup_ms=0.0, generation_ms=None, lease_acquired=True,
        )

    def get_or_generate(
        self,
        resolved: ResolvedFastener,
        options: Any = None,
        trusted_policy: GenerationPolicy | str = GenerationPolicy.PRODUCTION,
    ) -> ArtifactResult:
        started = time.perf_counter()
        policy = _normalise_policy(trusted_policy)
        opts = _normalise_options(options)
        if policy is GenerationPolicy.PRODUCTION and not resolved.production_supported:
            raise DatasetNotProductionEligible(
                "Production generation rejected a dataset that is not production eligible.",
                field="production_supported",
                dataset_id=resolved.standard.dataset_id,
                details={"blockers": list(resolved.production_blockers)},
            )
        key, namespace = cache_identity(resolved, opts, policy)
        self._maintenance()
        lookup_started = time.perf_counter()
        found = self._lookup(key, namespace, resolved, opts, acquire=True)
        lookup_ms = (time.perf_counter() - lookup_started) * 1000
        if found is not None:
            manifest, artifact_path = found
            return self._result_from_entry(
                key, namespace, manifest, artifact_path.parent,
                hit=True, lookup_ms=lookup_ms, generation_ms=None,
                lease_acquired=True,
            )
        with self._coordinator.slot(key):
            found = self._lookup(key, namespace, resolved, opts, acquire=True)
            if found is not None:
                manifest, artifact_path = found
                return self._result_from_entry(
                    key, namespace, manifest, artifact_path.parent,
                    hit=True, lookup_ms=(time.perf_counter() - lookup_started) * 1000,
                    generation_ms=None, lease_acquired=True,
                )
            self._ensure_capacity()
            stage = self._staging_dir(namespace)
            generation_started = time.perf_counter()
            try:
                generated = self._client.generate_fastener(
                    resolved,
                    options={"thread_representation": opts.thread_representation},
                    request_id=f"cache-{uuid.uuid4().hex}",
                    trusted_development=policy is GenerationPolicy.DEVELOPMENT,
                    artifact_destination=stage / "artifact.step",
                    max_artifact_bytes=protocol.MAX_STEP_ARTIFACT_BYTES,
                )
                generation_ms = (time.perf_counter() - generation_started) * 1000
                artifact = generated.get("artifact")
                if not isinstance(artifact, Mapping):
                    raise CacheStorageError("Worker did not return artifact metadata.")
                stage_artifact = stage / "artifact.step"
                if stage_artifact.is_symlink() or not stage_artifact.is_file():
                    raise CacheStorageError("Worker artifact is not a regular staged file.")
                if stage_artifact.stat().st_size > protocol.MAX_STEP_ARTIFACT_BYTES:
                    raise CacheStorageError("Worker artifact exceeds the accepted size limit.")
                if stage_artifact.stat().st_size != artifact.get("bytes"):
                    raise CacheStorageError("Worker artifact size changed before publication.")
                if hashlib.sha256(stage_artifact.read_bytes()).hexdigest() != artifact.get("sha256"):
                    raise CacheStorageError("Worker artifact digest changed before publication.")
                with _PUBLISH_LOCK:
                    self._ensure_capacity()
                    publication_started = time.perf_counter()
                    manifest = self._manifest_payload(resolved, opts, key, namespace, generated)
                    self._write_manifest(stage, manifest)
                    entry = self._entry_path(key, namespace)
                    published = False
                    try:
                        self._publish(stage, entry)
                        published = True
                    except FileExistsError:
                        try:
                            existing = self._load_manifest(entry, key, namespace, resolved, opts)
                        except _InvalidEntry:
                            self._quarantine(entry, namespace, key)
                            self._publish(stage, entry)
                            published = True
                            existing = manifest
                        shutil.rmtree(stage, ignore_errors=True)
                        if not published:
                            return self._result_from_entry(
                                key, namespace, existing, entry,
                                hit=True,
                                lookup_ms=(time.perf_counter() - lookup_started) * 1000,
                                generation_ms=generation_ms,
                            )
                    checked = self._load_manifest(entry, key, namespace, resolved, opts)
                    publication_ms = (time.perf_counter() - publication_started) * 1000
                    return self._result_from_entry(
                        key, namespace, checked, entry,
                        hit=False,
                        lookup_ms=lookup_ms,
                        generation_ms=generation_ms,
                        publication_ms=publication_ms,
                    )
            except Exception:
                shutil.rmtree(stage, ignore_errors=True)
                raise

    def close(self) -> None:
        """Placeholder for symmetry; the service owns no background thread."""
