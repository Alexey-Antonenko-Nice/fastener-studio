"""Local development configuration.

Values come from environment variables with the ``FS_`` prefix. There are no
secrets, no deployment targets and no Fin Studio references in M1.1.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_HOST = "127.0.0.1"
# Fin Studio uses 8765 (application) and 8766 (private tunnel); 8771 stays clear.
DEFAULT_PORT = 8771
DEFAULT_WORKER_TIMEOUT_SECONDS = 120.0
DEFAULT_PROBE_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_REQUEST_BYTES = 8192
# One CAD worker at a time per application process. The ceiling keeps a typo in
# FS_MAX_CONCURRENT_WORKERS from launching an unbounded number of OCC processes.
DEFAULT_MAX_CONCURRENT_WORKERS = 1
MAX_CONCURRENT_WORKERS = 8
ENVIRONMENTS = ("development", "test", "production")
DEFAULT_CACHE_ROOT = PROJECT_ROOT / "var" / "cache" / "fasteners"
DEFAULT_CACHE_MAX_BYTES = 512 * 1024 * 1024
DEFAULT_CACHE_MAX_ENTRIES = 1000
DEFAULT_CACHE_RETENTION_DAYS = 30
DEFAULT_CACHE_WAIT_SECONDS = 130.0
DEFAULT_PREVIEW_CACHE_MAX_BYTES = 256 * 1024 * 1024
DEFAULT_PREVIEW_CACHE_MAX_ENTRIES = 1000
DEFAULT_PREVIEW_CACHE_RETENTION_DAYS = 30
DEFAULT_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS = 3600
DEFAULT_CATALOGUE_DIR = PROJECT_ROOT / "data" / "datasets"
DEFAULT_ARTIFACT_ID_TTL_SECONDS = 3600
DEFAULT_ADMIN_PAGE_SIZE = 50


class ConfigurationError(ValueError):
    """Raised when configuration cannot be interpreted or is inconsistent."""


def _env_text(name: str, default: str) -> str:
    raw = os.environ.get(name)
    if raw is None:
        return default
    stripped = raw.strip()
    return stripped or default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer, got {raw!r}.") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number, got {raw!r}.") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"{name} must be a boolean, got {raw!r}.")


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings for one application instance."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    environment: str = "development"
    debug: bool = False
    worker_timeout_seconds: float = DEFAULT_WORKER_TIMEOUT_SECONDS
    worker_probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES
    max_concurrent_workers: int = DEFAULT_MAX_CONCURRENT_WORKERS
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    job_root: Path | None = None
    cache_root: Path = DEFAULT_CACHE_ROOT
    cache_max_bytes: int = DEFAULT_CACHE_MAX_BYTES
    cache_max_entries: int = DEFAULT_CACHE_MAX_ENTRIES
    cache_retention_days: int = DEFAULT_CACHE_RETENTION_DAYS
    cache_wait_seconds: float = DEFAULT_CACHE_WAIT_SECONDS
    preview_cache_max_bytes: int = DEFAULT_PREVIEW_CACHE_MAX_BYTES
    preview_cache_max_entries: int = DEFAULT_PREVIEW_CACHE_MAX_ENTRIES
    preview_cache_retention_days: int = DEFAULT_PREVIEW_CACHE_RETENTION_DAYS
    preview_cache_staging_max_age_seconds: int = DEFAULT_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS
    catalogue_dir: Path = DEFAULT_CATALOGUE_DIR
    development_enabled: bool = False
    artifact_id_ttl_seconds: int = DEFAULT_ARTIFACT_ID_TTL_SECONDS
    artifact_id_secret: str | None = None
    url_prefix: str = ""
    download_events_dir: Path | None = None
    admin_username: str | None = None
    admin_password: str | None = field(default=None, repr=False)
    admin_page_size: int = DEFAULT_ADMIN_PAGE_SIZE

    def __post_init__(self) -> None:
        if self.url_prefix and (
            not re.fullmatch(r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", self.url_prefix)
            or self.url_prefix.split("/")[1] == "api"
        ):
            raise ConfigurationError(
                "FS_URL_PREFIX must be empty or a slash-prefixed path of URL-safe segments "
                "without a trailing slash; it cannot start with /api."
            )
        if not self.host:
            raise ConfigurationError("FS_HOST must not be empty.")
        if not 1 <= self.port <= 65535:
            raise ConfigurationError(f"FS_PORT must be between 1 and 65535, got {self.port}.")
        if self.environment not in ENVIRONMENTS:
            raise ConfigurationError(
                f"FS_ENV must be one of {', '.join(ENVIRONMENTS)}; got {self.environment!r}."
            )
        if self.worker_timeout_seconds <= 0:
            raise ConfigurationError("FS_WORKER_TIMEOUT must be greater than zero.")
        if self.worker_probe_timeout_seconds <= 0:
            raise ConfigurationError("FS_WORKER_PROBE_TIMEOUT must be greater than zero.")
        if self.max_request_bytes < 1024:
            raise ConfigurationError("FS_MAX_REQUEST_BYTES must be at least 1024.")
        if isinstance(self.max_concurrent_workers, bool) or not isinstance(
            self.max_concurrent_workers, int
        ):
            raise ConfigurationError("FS_MAX_CONCURRENT_WORKERS must be an integer.")
        if not 1 <= self.max_concurrent_workers <= MAX_CONCURRENT_WORKERS:
            raise ConfigurationError(
                "FS_MAX_CONCURRENT_WORKERS must be between "
                f"1 and {MAX_CONCURRENT_WORKERS}, got {self.max_concurrent_workers}."
            )
        if not self.frontend_dir.is_dir():
            raise ConfigurationError(f"Frontend directory not found: {self.frontend_dir}.")
        if self.job_root is not None and not self.job_root.exists():
            raise ConfigurationError(f"FS_JOB_ROOT does not exist: {self.job_root}.")
        if self.cache_max_bytes < 1:
            raise ConfigurationError("FS_CACHE_MAX_BYTES must be greater than zero.")
        if self.cache_max_entries < 1:
            raise ConfigurationError("FS_CACHE_MAX_ENTRIES must be greater than zero.")
        if self.cache_retention_days < 0:
            raise ConfigurationError("FS_CACHE_RETENTION_DAYS must not be negative.")
        if self.cache_wait_seconds <= 0:
            raise ConfigurationError("FS_CACHE_WAIT_SECONDS must be greater than zero.")
        if self.preview_cache_max_bytes < 1:
            raise ConfigurationError("FS_PREVIEW_CACHE_MAX_BYTES must be greater than zero.")
        if self.preview_cache_max_entries < 1:
            raise ConfigurationError("FS_PREVIEW_CACHE_MAX_ENTRIES must be greater than zero.")
        if self.preview_cache_retention_days < 0:
            raise ConfigurationError("FS_PREVIEW_CACHE_RETENTION_DAYS must not be negative.")
        if self.preview_cache_staging_max_age_seconds < 1:
            raise ConfigurationError("FS_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS must be greater than zero.")
        if self.artifact_id_ttl_seconds <= 0:
            raise ConfigurationError("FS_ARTIFACT_ID_TTL must be greater than zero.")
        if self.admin_page_size < 1 or self.admin_page_size > 200:
            raise ConfigurationError("FS_ADMIN_PAGE_SIZE must be between 1 and 200.")
        if self.download_events_dir is not None:
            events_dir = Path(self.download_events_dir)
            if not events_dir.is_absolute():
                raise ConfigurationError("FS_DOWNLOAD_EVENTS_DIR must be an absolute path.")
            resolved_events = events_dir.resolve()
            project = PROJECT_ROOT.resolve()
            cache = Path(self.cache_root).resolve()
            if resolved_events == project or project in resolved_events.parents:
                raise ConfigurationError("FS_DOWNLOAD_EVENTS_DIR must be outside the repository.")
            if resolved_events == cache or cache in resolved_events.parents:
                raise ConfigurationError("FS_DOWNLOAD_EVENTS_DIR must be outside the artifact cache.")
        if bool(self.admin_username) != bool(self.admin_password):
            raise ConfigurationError("FS_ADMIN_USERNAME and FS_ADMIN_PASSWORD must be set together.")
        if self.admin_username and self.download_events_dir is None:
            raise ConfigurationError("Admin dashboard requires FS_DOWNLOAD_EVENTS_DIR.")
        if self.development_enabled and self.environment not in {"development", "test"}:
            raise ConfigurationError(
                "Development generation can only be enabled in development or test."
            )
        if self.development_enabled and self.host not in {"127.0.0.1", "localhost", "::1"}:
            raise ConfigurationError(
                "Development generation requires a loopback host; "
                "set FS_HOST=127.0.0.1 (or localhost/::1)."
            )

    @classmethod
    def from_env(cls) -> "Settings":
        job_root = _env_text("FS_JOB_ROOT", "")
        return cls(
            host=_env_text("FS_HOST", DEFAULT_HOST),
            port=_env_int("FS_PORT", DEFAULT_PORT),
            environment=_env_text("FS_ENV", "development"),
            debug=_env_bool("FS_DEBUG", False),
            worker_timeout_seconds=_env_float("FS_WORKER_TIMEOUT", DEFAULT_WORKER_TIMEOUT_SECONDS),
            worker_probe_timeout_seconds=_env_float(
                "FS_WORKER_PROBE_TIMEOUT", DEFAULT_PROBE_TIMEOUT_SECONDS
            ),
            max_request_bytes=_env_int("FS_MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES),
            max_concurrent_workers=_env_int(
                "FS_MAX_CONCURRENT_WORKERS", DEFAULT_MAX_CONCURRENT_WORKERS
            ),
            job_root=Path(job_root) if job_root else None,
            cache_root=Path(_env_text("FS_CACHE_ROOT", str(DEFAULT_CACHE_ROOT))),
            cache_max_bytes=_env_int("FS_CACHE_MAX_BYTES", DEFAULT_CACHE_MAX_BYTES),
            cache_max_entries=_env_int("FS_CACHE_MAX_ENTRIES", DEFAULT_CACHE_MAX_ENTRIES),
            cache_retention_days=_env_int("FS_CACHE_RETENTION_DAYS", DEFAULT_CACHE_RETENTION_DAYS),
            cache_wait_seconds=_env_float("FS_CACHE_WAIT_SECONDS", DEFAULT_CACHE_WAIT_SECONDS),
            preview_cache_max_bytes=_env_int("FS_PREVIEW_CACHE_MAX_BYTES", DEFAULT_PREVIEW_CACHE_MAX_BYTES),
            preview_cache_max_entries=_env_int("FS_PREVIEW_CACHE_MAX_ENTRIES", DEFAULT_PREVIEW_CACHE_MAX_ENTRIES),
            preview_cache_retention_days=_env_int("FS_PREVIEW_CACHE_RETENTION_DAYS", DEFAULT_PREVIEW_CACHE_RETENTION_DAYS),
            preview_cache_staging_max_age_seconds=_env_int("FS_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS", DEFAULT_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS),
            catalogue_dir=Path(_env_text("FS_CATALOGUE_DIR", str(DEFAULT_CATALOGUE_DIR))),
            development_enabled=_env_bool("FS_DEVELOPMENT_ENABLED", False),
            artifact_id_ttl_seconds=_env_int("FS_ARTIFACT_ID_TTL", DEFAULT_ARTIFACT_ID_TTL_SECONDS),
            artifact_id_secret=_env_text("FS_ARTIFACT_ID_SECRET", "") or None,
            url_prefix=_env_text("FS_URL_PREFIX", ""),
            download_events_dir=(Path(_env_text("FS_DOWNLOAD_EVENTS_DIR", "")) if _env_text("FS_DOWNLOAD_EVENTS_DIR", "") else None),
            admin_username=_env_text("FS_ADMIN_USERNAME", "") or None,
            admin_password=_env_text("FS_ADMIN_PASSWORD", "") or None,
            admin_page_size=_env_int("FS_ADMIN_PAGE_SIZE", DEFAULT_ADMIN_PAGE_SIZE),
        )

    @property
    def download_recording_enabled(self) -> bool:
        return self.download_events_dir is not None

    @property
    def admin_enabled(self) -> bool:
        return bool(self.download_events_dir and self.admin_username and self.admin_password)

    @property
    def is_development(self) -> bool:
        return self.environment == "development"
