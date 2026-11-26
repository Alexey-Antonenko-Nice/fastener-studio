"""Health, version and diagnostic endpoints."""

from __future__ import annotations

from fastener_studio import API_VERSION, __version__
from fastener_studio.cad.client import WorkerCrash, WorkerOperationError, WorkerTimeout


def test_health_reports_application_only(client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["service"] == "fastener-studio"
    assert body["version"] == __version__
    assert body["checks"]["application"]["status"] == "ok"
    assert body["checks"]["cad_worker"]["status"] == "not_checked"


def test_health_does_not_start_a_worker(client, stub_worker) -> None:
    client.get("/api/health")
    assert stub_worker.calls == []


def test_cad_health_runs_a_bounded_probe(client, settings, stub_worker) -> None:
    response = client.get("/api/health/cad")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["checks"]["application"]["status"] == "ok"
    assert body["checks"]["cad_worker"]["status"] == "ok"
    assert body["checks"]["cad_worker"]["runtime"]["cadquery"] == "2.8.0"
    assert stub_worker.calls == [("ping", settings.worker_probe_timeout_seconds)]


def test_cad_health_degrades_on_timeout(app, client) -> None:
    app.extensions["fastener_studio.worker"].error = WorkerTimeout(5)
    response = client.get("/api/health/cad")
    assert response.status_code == 503
    body = response.get_json()
    assert body["status"] == "degraded"
    assert body["checks"]["application"]["status"] == "ok"
    assert body["checks"]["cad_worker"]["status"] == "unavailable"
    assert body["checks"]["cad_worker"]["code"] == "worker_timeout"


def test_cad_health_degrades_on_crash(app, client) -> None:
    app.extensions["fastener_studio.worker"].error = WorkerCrash("worker exited")
    response = client.get("/api/health/cad")
    assert response.status_code == 503
    assert response.get_json()["checks"]["cad_worker"]["code"] == "worker_crashed"


def test_version_endpoint(client) -> None:
    response = client.get("/api/version")
    assert response.status_code == 200
    body = response.get_json()
    assert body["service"] == "fastener-studio"
    assert body["version"] == __version__
    assert body["api_version"] == API_VERSION
    assert body["protocol_version"] == 1
    assert body["python"].startswith("3.13")
    assert body["cad_stack"] == "reported by GET /api/health/cad"


def test_diagnostic_endpoint_returns_worker_result(app, client) -> None:
    app.extensions["fastener_studio.worker"].result = {
        "operation": "diagnostic_box",
        "checks": {"volume": True},
        "problems": [],
    }
    response = client.post("/api/diagnostics/box")
    assert response.status_code == 200
    body = response.get_json()
    assert body["ok"] is True
    assert body["diagnostic"]["checks"] == {"volume": True}
    assert body["diagnostic"]["problems"] == []


def test_diagnostic_accepts_empty_json_object(client) -> None:
    assert client.post("/api/diagnostics/box", json={}).status_code == 200


def test_diagnostic_rejects_client_parameters(client) -> None:
    response = client.post("/api/diagnostics/box", json={"size_mm": [1, 2, 3]})
    assert response.status_code == 400
    body = response.get_json()
    assert body["error"]["code"] == "invalid_request"
    assert body["error"]["fields"] == ["size_mm"]


def test_diagnostic_rejects_non_json_body(client) -> None:
    response = client.post(
        "/api/diagnostics/box", data="size_mm=1", content_type="text/plain"
    )
    assert response.status_code == 415
    assert response.get_json()["error"]["code"] == "unsupported_media_type"


def test_diagnostic_maps_worker_operation_error(app, client) -> None:
    app.extensions["fastener_studio.worker"].error = WorkerOperationError(
        "The CAD worker could not complete the operation.", code="worker_failure"
    )
    response = client.post("/api/diagnostics/box")
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "worker_failure"
