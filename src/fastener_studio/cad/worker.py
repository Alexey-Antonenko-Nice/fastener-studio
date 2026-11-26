"""Isolated CAD worker process.

Started by :class:`fastener_studio.cad.client.WorkerClient` as::

    python -m fastener_studio.cad.worker --work-dir <server-created directory>

Exactly one JSON request is read from stdin and exactly one JSON response is
written to stdout. CadQuery is imported lazily, so a malformed request costs no
CAD startup and protocol tests never load the kernel.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import traceback
from importlib import metadata
from pathlib import Path
from typing import Any

from .. import __version__
from . import protocol


def _emit(payload: dict[str, Any]) -> None:
    json.dump(payload, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    sys.stdout.flush()


def _work_directory(value: str) -> Path:
    path = Path(value)
    if not path.is_dir():
        raise argparse.ArgumentTypeError(f"work directory does not exist: {value}")
    if not os.access(path, os.W_OK):
        raise argparse.ArgumentTypeError(f"work directory is not writable: {value}")
    return path


def _distribution_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:  # pragma: no cover - broken environment
        return "unknown"


def _ping() -> dict[str, Any]:
    import cadquery  # noqa: F401  # proves the kernel imports in this process

    return {
        "operation": "ping",
        "protocol_version": protocol.PROTOCOL_VERSION,
        "worker_version": __version__,
        "python": platform.python_version(),
        "cadquery": _distribution_version("cadquery"),
        "ocp": _distribution_version("cadquery-ocp"),
    }


def _diagnostic_box(work_dir: Path) -> dict[str, Any]:
    from ..export.step import compare_shapes, export_step, import_step, sha256_file
    from ..geometry.diagnostic import build_diagnostic_box, evaluate_diagnostic

    started = time.perf_counter()
    solid = build_diagnostic_box()
    evaluation = evaluate_diagnostic(solid)

    step_path = work_dir / "diagnostic_box.step"
    export_step(solid, step_path)
    reimported = import_step(step_path)
    comparison = compare_shapes(solid, reimported)

    step_bytes = step_path.stat().st_size
    checks = dict(evaluation["checks"])
    checks.update(
        {
            "step_export": step_bytes > 0,
            "step_reimport": comparison["candidate"]["solid_count"] == 1,
            "reimport_equivalence": comparison["ok"],
        }
    )
    return {
        "operation": "diagnostic_box",
        "kind": "diagnostic",
        "not_a_fastener": True,
        "expected": evaluation["expected"],
        "measured": evaluation["measured"],
        "checks": checks,
        "tolerances": evaluation["tolerances"],
        "problems": evaluation["problems"] + comparison["differences"],
        "step": {
            "filename": step_path.name,
            "bytes": step_bytes,
            "sha256": sha256_file(step_path),
        },
        "reimport": comparison["candidate"],
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fastener-studio-cad-worker",
        description="Isolated CAD worker (one request in, one response out).",
    )
    parser.add_argument("--work-dir", required=True, type=_work_directory)
    args = parser.parse_args(argv)

    raw = sys.stdin.buffer.read(protocol.MAX_REQUEST_BYTES + 1)
    try:
        op, _params = protocol.decode_request(raw)
    except protocol.WorkerRequestError as exc:
        _emit(protocol.error_response("invalid_request", str(exc)))
        return 2

    try:
        if op == "ping":
            result = _ping()
        elif op == "diagnostic_box":
            result = _diagnostic_box(args.work_dir)
        else:  # pragma: no cover - decode_request already restricts operations
            raise protocol.WorkerRequestError(f"Unsupported operation {op!r}.")
    except protocol.WorkerRequestError as exc:
        _emit(protocol.error_response("invalid_request", str(exc), op=op))
        return 2
    except Exception:
        traceback.print_exc(file=sys.stderr)
        _emit(
            protocol.error_response(
                "worker_failure",
                "The CAD worker could not complete the operation.",
                op=op,
            )
        )
        return 1

    _emit(protocol.ok_response(op, result))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
