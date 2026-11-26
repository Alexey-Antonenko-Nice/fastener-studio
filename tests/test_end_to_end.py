"""End-to-end: HTTP API -> real subprocess CAD worker -> STEP -> verification.

Requires CadQuery and takes a few seconds per test; marked ``cad``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.config import Settings

pytestmark = pytest.mark.cad

EXPECTED_SIZE_MM = [40.0, 20.0, 10.0]


def _client(tmp_path: Path):
    settings = Settings(
        environment="test",
        job_root=tmp_path,
        worker_timeout_seconds=180.0,
        worker_probe_timeout_seconds=180.0,
    )
    return create_app(settings).test_client()


def test_worker_ping_reports_the_pinned_cad_stack(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.get("/api/health/cad")
    assert response.status_code == 200
    body = response.get_json()
    runtime = body["checks"]["cad_worker"]["runtime"]
    assert runtime["cadquery"] == "2.8.0"
    assert runtime["ocp"] == "7.9.3.1.1"
    assert runtime["protocol_version"] == 1
    assert runtime["python"].startswith("3.13")
    assert list(tmp_path.iterdir()) == []


def test_diagnostic_box_end_to_end(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post("/api/diagnostics/box")
    assert response.status_code == 200
    diagnostic = response.get_json()["diagnostic"]

    assert diagnostic["not_a_fastener"] is True
    assert diagnostic["problems"] == []
    assert all(diagnostic["checks"].values()), diagnostic["checks"]

    measured = diagnostic["measured"]
    assert measured["solid_count"] == 1
    assert measured["valid"] is True
    assert measured["size_mm"] == pytest.approx(EXPECTED_SIZE_MM, abs=1e-6)
    assert measured["volume_mm3"] == pytest.approx(8000.0, rel=1e-6)

    assert diagnostic["reimport"]["solid_count"] == 1
    assert diagnostic["reimport"]["valid"] is True
    assert diagnostic["reimport"]["volume_mm3"] == pytest.approx(8000.0, rel=1e-6)

    step = diagnostic["step"]
    assert step["filename"] == "diagnostic_box.step"
    assert step["bytes"] > 1000
    assert len(step["sha256"]) == 64

    assert list(tmp_path.iterdir()) == []
