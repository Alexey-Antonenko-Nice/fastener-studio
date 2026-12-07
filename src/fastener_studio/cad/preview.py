"""Application-side preview orchestration.

The Flask process deliberately imports no CadQuery/OCP code.  Preview meshes are
produced by the isolated worker from an application-owned copy of the verified
STEP cache artifact.  This foundation does not persist previews; it exposes the
identity and API contract needed for a future preview sidecar cache.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import Settings
from ..domain.errors import ApiError
from . import protocol
from .cache import KERNEL_COMPATIBILITY
from .client import WorkerClient

PREVIEW_EXPORTER_REVISION = "tessellation-m1.6.4.1-v1"
PREVIEW_CONTENT_TYPE = "application/vnd.fastener.preview-mesh"
PREVIEW_SETTINGS = {
    "format": protocol.PREVIEW_FORMAT,
    "format_version": protocol.PREVIEW_FORMAT_VERSION,
    "linear_deflection_mm": protocol.PREVIEW_LINEAR_DEFLECTION_MM,
    "angular_deflection_rad": protocol.PREVIEW_ANGULAR_DEFLECTION_RAD,
    "crease_angle_deg": protocol.PREVIEW_CREASE_ANGLE_DEG,
    "exporter_revision": PREVIEW_EXPORTER_REVISION,
    "kernel_compatibility": KERNEL_COMPATIBILITY,
}


def preview_identity(source_sha256: str, *, settings: dict[str, Any] | None = None) -> str:
    """Deterministic preview identity, separate from the STEP cache identity."""

    payload = {
        "source_sha256": source_sha256,
        "settings": {**PREVIEW_SETTINGS, **(settings or {})},
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(slots=True)
class PreviewData:
    data: bytes
    identity: str
    source_sha256: str
    metadata: dict[str, Any]
    cache_hit: bool = False
    cache_key: str | None = None
    _release: Any = None

    def close(self) -> None:
        if self._release is not None:
            self._release()
            self._release = None


class PreviewService:
    """Generate a bounded preview from a verified STEP artifact."""

    def __init__(self, settings: Settings, client: WorkerClient | None = None) -> None:
        self._settings = settings
        self._client = client or WorkerClient(settings)

    def generate(
        self,
        step_path: Path | str,
        *,
        source_sha256: str,
        source_bytes: int,
        timeout: float | None = None,
        max_preview_bytes: int | None = None,
    ) -> PreviewData:
        root = self._settings.job_root
        temporary = Path(tempfile.mkdtemp(prefix="fastener-preview-", dir=str(root) if root else None))
        try:
            destination = temporary / "preview.bin"
            result = self._client.tessellate_artifact(
                Path(step_path),
                source_sha256=source_sha256,
                source_bytes=source_bytes,
                timeout=timeout,
                preview_destination=destination,
                max_preview_bytes=max_preview_bytes or protocol.MAX_PREVIEW_ARTIFACT_BYTES,
            )
            data = destination.read_bytes()
            preview = result.get("preview")
            if not isinstance(preview, dict):
                raise PreviewUnavailable("Preview metadata is unavailable.")
            if preview.get("source_sha256") != source_sha256:
                raise PreviewUnavailable("Preview source identity does not match the artifact.")
            if preview.get("bytes") != len(data) or preview.get("sha256") != hashlib.sha256(data).hexdigest():
                raise PreviewUnavailable("Preview integrity check failed.")
            validation = preview.get("validation")
            if not isinstance(validation, dict) or not validation.get("ok"):
                raise PreviewUnavailable("Preview mesh validation failed.", details={"problems": (validation or {}).get("problems", [])})
            if int(preview.get("vertex_count", 0)) > protocol.MAX_PREVIEW_VERTICES:
                raise PreviewUnavailable("Preview vertex count exceeds the resource limit.")
            if int(preview.get("triangle_count", 0)) > protocol.MAX_PREVIEW_TRIANGLES:
                raise PreviewUnavailable("Preview triangle count exceeds the resource limit.")
            identity = preview_identity(source_sha256)
            metadata = {
                **preview,
                "identity": identity,
                "content_type": PREVIEW_CONTENT_TYPE,
                "source_artifact_sha256": source_sha256,
                "source_artifact_bytes": int(source_bytes),
            }
            return PreviewData(data=data, identity=identity, source_sha256=source_sha256, metadata=metadata)
        finally:
            import shutil
            shutil.rmtree(temporary, ignore_errors=True)


class PreviewUnavailable(ApiError):
    """Application-level preview failure with a structured API error."""

    status = 503
    code = "preview_unavailable"
