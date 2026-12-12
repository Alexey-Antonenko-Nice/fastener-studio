"""Production WSGI entry point for Fastener Studio.

Run with ``python -m fastener_studio.production``. This uses Waitress, requires
``FS_ENV=production`` and a persistent ``FS_ARTIFACT_ID_SECRET``, and binds to
loopback by default. The development entry point is unchanged.
"""
from __future__ import annotations

import argparse
import dataclasses
from pathlib import Path

from waitress import serve

from . import __version__
from .app import create_app
from .config import Settings


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="fastener-studio-production")
    parser.add_argument("--host", help="Bind address; defaults to FS_HOST or 127.0.0.1.")
    parser.add_argument("--port", type=int, help="Port; defaults to FS_PORT or 8772.")
    parser.add_argument("--threads", type=int, default=4, help="Waitress worker threads (default 4).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = Settings.from_env()
    overrides: dict[str, object] = {}
    if args.host:
        overrides["host"] = args.host
    if args.port:
        overrides["port"] = args.port
    if overrides:
        settings = dataclasses.replace(settings, **overrides)
    if settings.environment != "production":
        raise SystemExit("Set FS_ENV=production for the production server.")
    if settings.development_enabled:
        raise SystemExit("FS_DEVELOPMENT_ENABLED must be false in production.")
    if not settings.artifact_id_secret:
        raise SystemExit("FS_ARTIFACT_ID_SECRET must be set to a persistent value in production.")
    if not settings.catalogue_dir.is_dir():
        raise SystemExit(f"Production catalogue directory not found: {settings.catalogue_dir}")
    if args.threads < 1:
        raise SystemExit("--threads must be at least 1.")
    app = create_app(settings)
    print(f"Fastener Studio {__version__} production on http://{settings.host}:{settings.port}")
    print(f"Catalogue: {settings.catalogue_dir}")
    serve(app, host=settings.host, port=settings.port, threads=args.threads)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
