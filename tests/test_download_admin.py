"""Private STEP-download event history and admin dashboard tests."""
from __future__ import annotations

import base64
import csv
import dataclasses
import hashlib
from datetime import datetime, timezone
import io
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from fastener_studio.admin.downloads import DownloadEvent, DownloadEventStore
from fastener_studio.app import create_app
from fastener_studio.config import ConfigurationError, Settings

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "datasets"
TODAY = datetime.now(timezone.utc).date().isoformat()
ADMIN_USER = "download-admin"
ADMIN_PASSWORD = "correct-horse-battery-staple"
def _auth(username: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": "Basic " + token}


AUTH = _auth(ADMIN_USER, ADMIN_PASSWORD)
PAYLOAD = {
    "category": "headed_fastener",
    "head": "hex",
    "drive": "external_hex",
    "diameter_mm": "6",
    "pitch_mm": "1",
    "length_mm": "20",
    "thread_coverage": "full",
    "representation": "visual",
    "standard": {"system": "ISO", "number": "4017", "edition": "2014"},
}


@pytest.fixture
def private_tmp_path():
    with tempfile.TemporaryDirectory() as directory:
        yield Path(directory)


def _settings(tmp_path: Path, *, prefix: str = "", admin_username: str = ADMIN_USER, admin_password: str = ADMIN_PASSWORD) -> Settings:
    cache = tmp_path / "cache"
    events = tmp_path / "events"
    cache.mkdir(parents=True, exist_ok=True)
    events.mkdir(parents=True, exist_ok=True)
    return Settings(
        environment="test",
        catalogue_dir=CATALOGUE,
        cache_root=cache,
        download_events_dir=events,
        admin_username=admin_username,
        admin_password=admin_password,
        admin_page_size=2,
        url_prefix=prefix,
        artifact_id_secret="admin-test-secret-0123456789abcdef",
    )


def _event(index: int, *, day: str = "2026-12-12") -> DownloadEvent:
    return DownloadEvent(
        occurred_at_utc=f"{day}T12:{index:02d}:00Z",
        dataset_id="iso-4017-2014-m6-full-hex",
        dataset_revision="2026-12-12.1",
        standard_designation="ISO 4017:2014",
        diameter_mm="6.0",
        pitch_mm="1.0",
        nominal_length_mm="20.0",
        thread_appearance="visual",
        filename=f"HexBolt_D6.0_L20.0_P1.0_Full_Visual_ISO4017-2014-{index}.step",
        bytes=244882,
        sha256="f8576be3a58414fdffefdbbe0fea3f2700e0a9d4932520d77ecafd7f54fb35d3",
    )


def test_admin_is_disabled_until_configured(tmp_path):
    settings = Settings(
        environment="test",
        catalogue_dir=CATALOGUE,
        cache_root=tmp_path / "cache",
        artifact_id_secret="admin-test-secret-0123456789abcdef",
    )
    app = create_app(settings)
    client = app.test_client()
    for path in ("/admin/", "/admin/api/summary", "/admin/export.csv", "/fastener-studio/admin/"):
        assert client.get(path).status_code == 404


def test_admin_auth_protects_fastener_dashboard_on_prefix_and_staging_root(private_tmp_path):
    # Fin Studio owns /admin; Fastener Studio is always namespaced under
    # /fastener-studio/admin, whether the host mounts it at that prefix or root.
    for prefix in ("/fastener-studio", ""):
        app = create_app(_settings(private_tmp_path / ("prefixed" if prefix else "root"), prefix=prefix))
        client = app.test_client()
        assert client.get("/admin/").status_code == 404
        for path in ("/", "/api/summary", "/api/events", "/export.csv"):
            url = "/fastener-studio/admin" + path
            response = client.get(url)
            assert response.status_code == 401, (prefix, url)
            assert response.headers["WWW-Authenticate"].startswith('Basic realm="Fastener Studio admin"')
            assert client.get(url, headers=AUTH).status_code == 200, (prefix, url)
        page = client.get("/fastener-studio/admin/", headers=AUTH)
        assert b"Files issued" in page.data
        assert page.headers["X-Robots-Tag"] == "noindex, nofollow"


def test_incorrect_non_ascii_username_is_rejected(private_tmp_path):
    app = create_app(_settings(private_tmp_path))
    client = app.test_client()
    response = client.get(
        "/fastener-studio/admin/",
        headers=_auth("döwnload-admin", ADMIN_PASSWORD),
    )
    assert response.status_code == 401


def test_incorrect_non_ascii_password_is_rejected(private_tmp_path):
    app = create_app(_settings(private_tmp_path))
    client = app.test_client()
    response = client.get(
        "/fastener-studio/admin/",
        headers=_auth(ADMIN_USER, "wróng-password"),
    )
    assert response.status_code == 401


def test_correct_non_ascii_password_authenticates_all_protected_routes(private_tmp_path):
    password = "pässwörd-éxample-0123456789"
    app = create_app(_settings(private_tmp_path, admin_password=password))
    client = app.test_client()
    headers = _auth(ADMIN_USER, password)
    for path in (
        "/fastener-studio/admin/",
        "/fastener-studio/admin/api/summary",
        "/fastener-studio/admin/api/events",
        "/fastener-studio/admin/export.csv",
    ):
        assert client.get(path, headers=headers).status_code == 200, path


def test_empty_dashboard_and_csv(private_tmp_path):
    app = create_app(_settings(private_tmp_path))
    client = app.test_client()
    page = client.get("/fastener-studio/admin/", headers=AUTH)
    assert page.status_code == 200
    assert b"No STEP downloads recorded for this UTC date range" in page.data
    summary = client.get(f"/fastener-studio/admin/api/summary?start={TODAY}&end={TODAY}", headers=AUTH).get_json()
    assert summary["metric"] == "Files issued"
    assert summary["total"] == 0 and summary["bytes"] == 0 and summary["breakdown"] == []
    assert summary["all_time"] == {"total": 0, "simplified": 0, "visual": 0}
    assert client.get("/fastener-studio/admin/api/summary?project=fin-studio", headers=AUTH).status_code == 400
    csv_response = client.get(f"/fastener-studio/admin/export.csv?start={TODAY}&end={TODAY}", headers=AUTH)
    rows = list(csv.reader(io.StringIO(csv_response.data.decode())))
    assert rows[0][0] == "project"
    assert len(rows) == 1


def test_store_filters_dates_paginates_and_handles_concurrent_writes(tmp_path):
    store = DownloadEventStore(tmp_path / "history")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda number: store.record(_event(number)), range(20)))
    assert store.summary("2026-12-11", "2026-12-11")["total"] == 0
    assert store.summary("2026-12-12", "2026-12-12")["total"] == 20
    page = store.events("2026-12-12", "2026-12-12", page=2, page_size=7)
    assert page["total"] == 20 and len(page["events"]) == 7
    with sqlite3.connect(store.path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(step_download_events)")}
    assert columns == {
        "id", "occurred_at_utc", "dataset_id", "dataset_revision",
        "standard_designation", "diameter_mm", "pitch_mm", "nominal_length_mm",
        "thread_appearance", "filename", "bytes", "sha256",
    }


def test_rejects_event_directory_inside_repository_or_cache(private_tmp_path):
    with pytest.raises(ConfigurationError):
        Settings(environment="test", cache_root=private_tmp_path / "cache", download_events_dir=ROOT / "events")
    with pytest.raises(ConfigurationError):
        Settings(environment="test", cache_root=private_tmp_path / "cache", download_events_dir=private_tmp_path / "cache" / "events")


@pytest.mark.cad
def test_real_download_counts_and_restart(private_tmp_path, caplog):
    settings = _settings(private_tmp_path)
    settings = dataclasses.replace(settings, environment="production")
    app = create_app(settings)
    client = app.test_client()
    generated = client.post("/api/v1/generate", json=PAYLOAD)
    assert generated.status_code == 200, generated.get_json()
    artifact = generated.get_json()["artifact"]
    preview = client.get(artifact["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["X-Preview-Source-Sha256"] == artifact["sha256"]
    assert client.get(f"/fastener-studio/admin/api/summary?start={TODAY}&end={TODAY}", headers=AUTH).get_json()["total"] == 0

    with closing(client.get(artifact["download_url"])) as first:
        assert first.status_code == 200 and len(first.data) == artifact["bytes"]
        assert hashlib.sha256(first.data).hexdigest() == artifact["sha256"]
    with closing(client.get(artifact["download_url"])) as second:
        assert second.status_code == 200 and hashlib.sha256(second.data).hexdigest() == artifact["sha256"]
    summary = client.get(f"/fastener-studio/admin/api/summary?start={TODAY}&end={TODAY}", headers=AUTH).get_json()
    assert summary["total"] == 2
    assert summary["breakdown"][0]["dataset_id"] == "iso-4017-2014-m6-full-hex"
    assert summary["breakdown"][0]["standard_designation"] == "ISO 4017:2014"
    assert summary["breakdown"][0]["diameter_mm"] == "6.0"
    assert summary["breakdown"][0]["nominal_length_mm"] == "20.0"
    assert summary["breakdown"][0]["thread_appearance"] == "visual"
    assert summary["all_time"] == {"total": 2, "simplified": 0, "visual": 2}

    client.get(artifact["metadata_url"])
    client.head(artifact["download_url"])
    assert client.get("/api/v1/artifacts/not-a-token/download", headers={"Range": "bytes=0-10"}).status_code == 404
    with closing(client.get(artifact["download_url"], headers={"Range": "bytes=0-10"})):
        pass
    assert client.get(f"/fastener-studio/admin/api/summary?start={TODAY}&end={TODAY}", headers=AUTH).get_json()["total"] == 2

    # A recorder failure must not break a valid download.
    app.extensions["fastener_studio.download_events"].record = lambda event: (_ for _ in ()).throw(RuntimeError("db down"))
    with closing(client.get(artifact["download_url"])) as response:
        assert response.status_code == 200
    assert "Could not record STEP download event" in caplog.text

    restarted = create_app(dataclasses.replace(settings, port=8788))
    restarted_client = restarted.test_client()
    assert restarted_client.get(f"/fastener-studio/admin/api/summary?start={TODAY}&end={TODAY}", headers=AUTH).get_json()["total"] == 2
    exported = restarted_client.get(f"/fastener-studio/admin/export.csv?start={TODAY}&end={TODAY}", headers=AUTH)
    rows = list(csv.DictReader(io.StringIO(exported.data.decode())))
    assert len(rows) == 2
    assert {row["sha256"] for row in rows} == {artifact["sha256"]}
    assert all(row["dataset_id"] == "iso-4017-2014-m6-full-hex" for row in rows)
