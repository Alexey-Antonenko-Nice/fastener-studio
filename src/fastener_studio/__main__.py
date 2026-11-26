"""Local development entry point: ``python -m fastener_studio``."""

from __future__ import annotations

import argparse
import dataclasses

from . import __version__
from .app import create_app
from .config import ConfigurationError, Settings


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fastener-studio",
        description="Run the Fastener Studio application locally (development only).",
    )
    parser.add_argument("--host", help="Bind address; defaults to FS_HOST or 127.0.0.1.")
    parser.add_argument("--port", type=int, help="Port; defaults to FS_PORT or 8771.")
    parser.add_argument("--debug", action="store_true", help="Enable Flask debug mode.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        settings = Settings.from_env()
    except ConfigurationError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    overrides: dict[str, object] = {}
    if args.host:
        overrides["host"] = args.host
    if args.port:
        overrides["port"] = args.port
    if args.debug:
        overrides["debug"] = True
    if overrides:
        settings = dataclasses.replace(settings, **overrides)

    if settings.environment != "development":
        raise SystemExit(
            "Only development serving is implemented in M1.1; keep FS_ENV=development. "
            "Public deployment is out of scope for this milestone."
        )

    app = create_app(settings)
    print(f"Fastener Studio {__version__} on http://{settings.host}:{settings.port}")
    print("Local development only. Press Ctrl+C to stop.")
    app.run(host=settings.host, port=settings.port, debug=settings.debug, use_reloader=False)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
