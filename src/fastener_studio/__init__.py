"""Fastener Studio application package (M1.1 foundation)."""

from importlib.metadata import PackageNotFoundError, version

try:  # installed distribution (editable install included)
    __version__ = version("fastener-studio")
except PackageNotFoundError:  # pragma: no cover - source tree without an install
    __version__ = "0.1.0"

API_VERSION = "1"

__all__ = ["API_VERSION", "__version__"]
