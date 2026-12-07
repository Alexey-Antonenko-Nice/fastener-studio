"""Real-worker integration for the persistent preview cache."""

from __future__ import annotations

import hashlib
from pathlib import Path

import cadquery as cq
import pytest

from fastener_studio.cad.cache import WorkerClient
from fastener_studio.cad.preview_cache import PreviewCacheService
from fastener_studio.config import Settings
from fastener_studio.export.step import export_step

pytestmark = pytest.mark.cad


def test_real_worker_cold_preview_then_persistent_hit(tmp_path: Path) -> None:
    step = tmp_path / "box.step"
    export_step(cq.Workplane("XY").box(10, 8, 6).val(), step)
    source_sha = hashlib.sha256(step.read_bytes()).hexdigest()
    settings = Settings(
        environment="test", cache_root=tmp_path,
        artifact_id_secret="preview-cache-real-0123456789abcdef",
    )
    worker = WorkerClient(settings)
    service = PreviewCacheService(settings, worker)
    cold = service.generate(step, source_sha256=source_sha, source_bytes=step.stat().st_size,
                            namespace="development", source_step_cache_key=None)
    assert cold.cache_hit is False
    assert cold.metadata["validation"]["ok"] is True
    cold.close()

    warm = service.generate(step, source_sha256=source_sha, source_bytes=step.stat().st_size,
                            namespace="development", source_step_cache_key=None)
    assert warm.cache_hit is True
    assert warm.data == cold.data
    warm.close()

    restarted = PreviewCacheService(settings, WorkerClient(settings))
    again = restarted.generate(step, source_sha256=source_sha, source_bytes=step.stat().st_size,
                               namespace="development", source_step_cache_key=None)
    assert again.cache_hit is True
    again.close()
