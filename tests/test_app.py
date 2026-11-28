"""Application factory, static frontend serving and routing behaviour."""

from __future__ import annotations


def test_factory_wires_settings_and_worker(app, settings, stub_worker) -> None:
    assert app.extensions["fastener_studio.settings"] is settings
    assert app.extensions["fastener_studio.worker"] is stub_worker


def test_index_is_served(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    body = response.get_data(as_text=True)
    assert "Fastener Studio" in body
    assert "/app.js" in body
    assert "/styles.css" in body


def test_static_assets_are_served(client) -> None:
    css = client.get("/styles.css")
    assert css.status_code == 200
    assert css.mimetype == "text/css"

    script = client.get("/app.js")
    assert script.status_code == 200
    assert script.mimetype == "text/javascript"


def test_unknown_asset_returns_structured_404(client) -> None:
    response = client.get("/missing.css")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_non_whitelisted_file_is_not_served(client) -> None:
    # The file exists in the project root but the frontend whitelist excludes .toml.
    response = client.get("/pyproject.toml")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_path_traversal_is_refused(client) -> None:
    response = client.get("/%2e%2e/pyproject.toml")
    assert response.status_code == 404


def test_unknown_api_route_returns_structured_json(client) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_method_not_allowed_is_structured(client) -> None:
    response = client.post("/api/version")
    assert response.status_code == 405
    assert response.get_json()["error"]["code"] == "method_not_allowed"


def test_request_id_is_attached(client) -> None:
    response = client.get("/api/health")
    request_id = response.headers["X-Request-Id"]
    assert len(request_id) == 12
    assert request_id != "-"


def test_api_security_headers(client) -> None:
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"

def test_no_public_geometry_generation_endpoint(client) -> None:
    rules = {rule.rule for rule in client.application.url_map.iter_rules()}
    assert not any(
        "geometry" in rule or "fastener" in rule for rule in rules
    ), sorted(rules)
