"""Structured error contract: one envelope, no internal detail leakage."""

from __future__ import annotations

import dataclasses

from fastener_studio.app import create_app


def test_malformed_json_is_rejected(client) -> None:
    response = client.post(
        "/api/diagnostics/box", data="{not json", content_type="application/json"
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


def test_oversized_payload_is_rejected(settings, stub_worker) -> None:
    small = dataclasses.replace(settings, max_request_bytes=1024)
    client = create_app(small, stub_worker).test_client()
    response = client.post(
        "/api/diagnostics/box", data=b"x" * 2048, content_type="application/json"
    )
    assert response.status_code == 413
    assert response.get_json()["error"]["code"] == "payload_too_large"


def test_unexpected_error_is_opaque(app, client) -> None:
    app.extensions["fastener_studio.worker"].error = RuntimeError(
        "secret detail at C:/internal/path"
    )
    response = client.post("/api/diagnostics/box")
    assert response.status_code == 500
    assert response.get_json()["error"]["code"] == "internal_error"
    text = response.get_data(as_text=True)
    assert "secret detail" not in text
    assert "C:/internal/path" not in text
    assert "Traceback" not in text


def test_every_error_uses_the_same_envelope(client) -> None:
    for path, expected in (("/api/missing", "not_found"), ("/missing.css", "not_found")):
        body = client.get(path).get_json()
        assert set(body) == {"error"}
        assert set(body["error"]) >= {"code", "message"}
        assert body["error"]["code"] == expected


def test_error_responses_are_not_cached(client) -> None:
    response = client.get("/api/missing")
    assert response.headers["Cache-Control"] == "no-store"


def test_404_does_not_leak_filesystem_paths(client) -> None:
    text = client.get("/api/missing").get_data(as_text=True)
    assert "fastener_studio" not in text.lower()
    assert "D:" not in text
