"""Isolated CAD worker process.

Started by :class:`fastener_studio.cad.client.WorkerClient` as::

    python -m fastener_studio.cad.worker --work-dir <server-created directory>

Exactly one JSON request is read from stdin and exactly one JSON response is
written to stdout. CadQuery is imported lazily, so a malformed request costs no
CAD startup and protocol tests never load the kernel.
"""

from __future__ import annotations

import argparse
import hashlib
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
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if len(raw) > protocol.MAX_RESPONSE_BYTES:
        payload = protocol.error_response(
            "response_too_large",
            "The CAD worker response exceeded the response size limit.",
            op=payload.get("op", "unknown"),
        )
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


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


def _generate_fastener(work_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    from ..domain.wire import resolved_from_wire
    from ..geometry.errors import InvalidGeometry
    from ..geometry.generation import GenerationPolicy, generate_fastener
    from ..geometry.options import GeometryOptions
    from ..export.step import compare_shapes, export_step, import_step, sha256_file

    started = time.perf_counter()
    request_id = params.get("request_id")
    if not isinstance(request_id, str) or not (1 <= len(request_id) <= 128):
        raise protocol.WorkerRequestError("request_id must be a 1-128 character string.")
    trusted = params.get("trusted_development", False)
    if not isinstance(trusted, bool):
        raise protocol.WorkerRequestError("trusted_development must be a boolean.")
    resolved = resolved_from_wire(params.get("resolved"))
    raw_options = params.get("options", {"thread_representation": "simplified"})
    if not isinstance(raw_options, dict):
        raise protocol.WorkerRequestError("options must be an object.")
    if set(raw_options) - {"thread_representation"}:
        raise protocol.WorkerRequestError("options contains unsupported fields.")
    options = GeometryOptions(thread_representation=raw_options.get("thread_representation", "simplified"))
    policy = GenerationPolicy.DEVELOPMENT if trusted else GenerationPolicy.PRODUCTION
    result = generate_fastener(resolved, options, policy)
    step_path = work_dir / "generated.step"
    export_step(result.solid, step_path)
    if step_path.stat().st_size > protocol.MAX_STEP_ARTIFACT_BYTES:
        raise InvalidGeometry(
            "Generated STEP artifact exceeds the accepted artifact size limit.",
            details={"bytes": step_path.stat().st_size, "limit": protocol.MAX_STEP_ARTIFACT_BYTES},
        )
    reimported = import_step(step_path)
    comparison = compare_shapes(result.solid, reimported)
    metadata = result.metadata
    return {
        "operation": "generate_fastener",
        "request_id": request_id,
        "family": result.family,
        "generator": result.generator,
        "category": result.category,
        "dataset_id": result.dataset_id,
        "dataset_revision": result.dataset_revision,
        "standard_designation": result.standard_designation,
        "standard_edition": result.standard_edition,
        "production_supported": result.production_supported,
        "requested_representation": result.requested_representation,
        "actual_representation": result.actual_representation,
        "resolved_identity": result.resolved_identity,
        "geometry_metadata": metadata,
        "measurements": result.measurements,
        "validation": result.validation,
        "artifact": {
            "filename": step_path.name,
            "bytes": step_path.stat().st_size,
            "sha256": sha256_file(step_path),
        },
        "reimport": comparison,
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def _tessellate_artifact(work_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    from ..export.step import sha256_file
    from .tessellation import build_preview

    started = time.perf_counter()
    source_sha = params.get("source_sha256")
    source_bytes = params.get("source_bytes")
    if not isinstance(source_sha, str) or len(source_sha) != 64 or any(
        char not in "0123456789abcdef" for char in source_sha
    ):
        raise protocol.WorkerRequestError("source_sha256 must be a lower-case SHA-256.")
    if not isinstance(source_bytes, int) or isinstance(source_bytes, bool) or not (0 < source_bytes <= protocol.MAX_STEP_ARTIFACT_BYTES):
        raise protocol.WorkerRequestError("source_bytes is outside the accepted bounds.")
    linear = params.get("linear_deflection")
    angular = params.get("angular_deflection")
    crease = params.get("crease_angle_deg")
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (linear, angular, crease)):
        raise protocol.WorkerRequestError("Tessellation settings must be numeric.")
    linear, angular, crease = float(linear), float(angular), float(crease)
    if not (0.005 <= linear <= 0.1 and 0.05 <= angular <= 0.5 and 20.0 <= crease <= 60.0):
        raise protocol.WorkerRequestError("Tessellation settings are outside the accepted bounds.")
    source = work_dir / "artifact.step"
    if source.is_symlink() or not source.is_file():
        raise protocol.WorkerRequestError("The preview source artifact is missing.")
    actual_bytes = source.stat().st_size
    if actual_bytes != source_bytes or sha256_file(source) != source_sha:
        raise protocol.WorkerRequestError("The preview source artifact does not match the requested identity.")
    payload, metadata = build_preview(
        source,
        source_sha256=source_sha,
        source_bytes=source_bytes,
        linear=linear,
        angular=angular,
        crease=crease,
    )
    from .tessellation import PREVIEW_FILENAME

    preview_path = work_dir / PREVIEW_FILENAME
    preview_path.write_bytes(payload)
    if preview_path.stat().st_size != len(payload):
        raise protocol.WorkerRequestError("Preview serialization produced an invalid file.")
    return {
        "operation": "tessellate_artifact",
        "source_sha256": source_sha,
        "source_bytes": source_bytes,
        "preview": {
            "filename": PREVIEW_FILENAME,
            "source_sha256": source_sha,
            "format": metadata["format"],
            "format_version": metadata["format_version"],
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "vertex_count": metadata["vertex_count"],
            "triangle_count": metadata["triangle_count"],
            "source_vertex_count": metadata["source_vertex_count"],
            "source_triangle_count": metadata["source_triangle_count"],
            "bbox_mm": metadata["bbox_mm"],
            "shape_bbox_mm": metadata["shape_bbox_mm"],
            "shape_volume_mm3": metadata["shape_volume_mm3"],
            "mesh_volume_mm3": metadata["mesh_volume_mm3"],
            "linear_deflection_mm": linear,
            "angular_deflection_rad": angular,
            "crease_angle_deg": crease,
            "validation": metadata["validation"],
            "timing": metadata["timing"],
        },
        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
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
        elif op == "generate_fastener":
            result = _generate_fastener(args.work_dir, _params)
        elif op == "tessellate_artifact":
            result = _tessellate_artifact(args.work_dir, _params)
        else:  # pragma: no cover - decode_request already restricts operations
            raise protocol.WorkerRequestError(f"Unsupported operation {op!r}.")
    except protocol.WorkerRequestError as exc:
        _emit(protocol.error_response("invalid_request", str(exc), op=op))
        return 2
    except (ValueError, KeyError, TypeError) as exc:
        _emit(protocol.error_response("invalid_request", str(exc), op=op))
        return 2
    except Exception as exc:
        from ..domain.errors import DomainError
        from ..geometry.errors import GeometryError
        if isinstance(exc, (DomainError, GeometryError)):
            _emit(protocol.error_response(exc.code, str(exc), op=op))
            return 3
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
