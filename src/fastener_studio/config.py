"""Local development configuration.

Values come from environment variables with the ``FS_`` prefix. There are no
secrets, no deployment targets and no Fin Studio references in M1.1.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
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
ENVIRONMENTS = ("development", "test")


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

    def __post_init__(self) -> None:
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
        )

    @property
    def is_development(self) -> bool:
        return self.environment == "development"
