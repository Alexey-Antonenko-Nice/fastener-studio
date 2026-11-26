"""Worker concurrency: configuration, saturation responses and slot release.

No CadQuery here: every test uses tiny Python stand-ins for the worker, so the
infrastructure suite stays fast.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading
from pathlib import Path

import pytest

from fastener_studio.app import create_app
from fastener_studio.cad.client import WorkerClient, WorkerCrash, WorkerTimeout
from fastener_studio.cad.concurrency import (
    WorkerGate,
    WorkerSaturated,
    current_process_gate,
    get_process_gate,
    reset_process_gate,
)
from fastener_studio.config import (
    MAX_CONCURRENT_WORKERS,
    ConfigurationError,
    Settings,
)
from support.processes import kill_pid_tree, wait_until

SUPPORT = Path(__file__).resolve().parent / "support"
OK_STUB = [
    sys.executable,
    "-c",
    (
        "import json,sys;r=json.loads(sys.stdin.read() or '{}');"
        "print(json.dumps({'protocol':1,'ok':True,'op':r.get('op','ping'),"
        "'result':{'stub':'ok'}}))"
    ),
]
CRASH_STUB = [sys.executable, "-c", "import sys;sys.exit(3)"]
SLEEPER = [
    sys.executable,
    "-c",
    "import os,time;print(os.getpid(),flush=True);time.sleep(60)",
]


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = {
        "environment": "test",
        "job_root": tmp_path,
        "worker_timeout_seconds": 10.0,
        "worker_probe_timeout_seconds": 10.0,
    }
    values.update(overrides)
    return Settings(**values)


def make_app(tmp_path: Path, *, limit: int = 1, command=None):
    settings = make_settings(tmp_path, max_concurrent_workers=limit)
    worker = WorkerClient(settings, command=command or OK_STUB)
    return create_app(settings, worker), worker


@contextlib.contextmanager
def blocked_run(client: WorkerClient, ready: Path, release: Path, op: str = "ping"):
    """Run one worker call in a thread and hold it until the release file exists."""

    outcome: dict[str, object] = {}

    def target() -> None:
        try:
            outcome["result"] = client.run(op)
        except BaseException as exc:  # noqa: BLE001 - surfaced by the test
            outcome["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    try:
        if not wait_until(ready.exists, timeout=30):
            raise AssertionError("the blocking worker did not start")
        yield outcome
    finally:
        release.write_text("release", encoding="utf-8")
        thread.join(timeout=30)
        if thread.is_alive() and client.last_process is not None:
            kill_pid_tree(client.last_process.pid)


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #


def test_default_limit_is_one(tmp_path: Path) -> None:
    assert make_settings(tmp_path).max_concurrent_workers == 1
    assert get_process_gate(1).limit == 1


def test_limit_can_be_configured_through_the_environment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FS_MAX_CONCURRENT_WORKERS", "3")
    settings = Settings.from_env()
    assert settings.max_concurrent_workers == 3
    assert get_process_gate(3).limit == 3


def test_default_limit_comes_from_the_environment_when_unset(monkeypatch) -> None:
    monkeypatch.delenv("FS_MAX_CONCURRENT_WORKERS", raising=False)
    assert Settings.from_env().max_concurrent_workers == 1


@pytest.mark.parametrize("value", [0, -1, MAX_CONCURRENT_WORKERS + 1, True, 2.5, "2"])
def test_invalid_limit_is_rejected(tmp_path: Path, value) -> None:
    with pytest.raises(ConfigurationError):
        make_settings(tmp_path, max_concurrent_workers=value)


@pytest.mark.parametrize("raw", ["0", "-1", "9", "abc", "1.5"])
def test_invalid_limit_from_environment_is_rejected(monkeypatch, raw: str) -> None:
    monkeypatch.setenv("FS_MAX_CONCURRENT_WORKERS", raw)
    with pytest.raises(ConfigurationError):
        Settings.from_env()


# --------------------------------------------------------------------------- #
# Gate behaviour
# --------------------------------------------------------------------------- #


def test_gate_counts_slots_and_rejects_without_blocking() -> None:
    gate = WorkerGate(2)
    assert gate.available == 2

    gate.acquire()
    gate.acquire()
    assert gate.available == 0
    assert gate.in_use == 2

    with pytest.raises(WorkerSaturated) as caught:
        gate.acquire()
    assert caught.value.status == 503
    assert caught.value.code == "worker_saturated"
    assert caught.value.headers["Retry-After"] == "1"
    assert gate.in_use == 2

    gate.release()
    assert gate.available == 1


def test_gate_detects_over_release() -> None:
    gate = WorkerGate(1)
    with pytest.raises(RuntimeError):
        gate.release()


def test_process_gate_is_shared_and_reusable() -> None:
    first = get_process_gate(1)
    second = get_process_gate(1)
    assert first is second
    assert current_process_gate() is first
    reset_process_gate()
    assert current_process_gate() is None


# --------------------------------------------------------------------------- #
# HTTP saturation
# --------------------------------------------------------------------------- #


def test_saturation_returns_structured_503(tmp_path: Path) -> None:
    app, worker = make_app(tmp_path)
    client = app.test_client()
    worker.gate.acquire()
    try:
        response = client.post("/api/diagnostics/box")
        assert response.status_code == 503
        body = response.get_json()
        assert body["error"]["code"] == "worker_saturated"
        assert body["error"]["details"]["max_concurrent_workers"] == 1
        assert response.headers["Retry-After"] == "1"
        assert worker.last_process is None
    finally:
        worker.gate.release()

    assert client.post("/api/diagnostics/box").status_code == 200


def test_saturated_request_starts_no_worker(tmp_path: Path) -> None:
    app, worker = make_app(tmp_path)
    client = app.test_client()
    worker.gate.acquire()
    try:
        client.post("/api/diagnostics/box")
        client.get("/api/health/cad")
        assert worker.last_process is None
        assert worker.gate.in_use == 1  # only the slot this test holds
    finally:
        worker.gate.release()


def test_cheap_health_endpoints_ignore_saturation(tmp_path: Path) -> None:
    app, worker = make_app(tmp_path)
    client = app.test_client()
    worker.gate.acquire()
    try:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/version").status_code == 200
        assert client.get("/").status_code == 200
    finally:
        worker.gate.release()


def test_deep_health_probe_shares_the_capacity(tmp_path: Path) -> None:
    app, worker = make_app(tmp_path)
    client = app.test_client()
    worker.gate.acquire()
    try:
        response = client.get("/api/health/cad")
        assert response.status_code == 503
        assert response.get_json()["error"]["code"] == "worker_saturated"
        assert response.headers["Retry-After"] == "1"
    finally:
        worker.gate.release()


def test_concurrent_http_requests_are_rejected_not_queued(tmp_path: Path) -> None:
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    app, worker = make_app(
        tmp_path,
        command=[sys.executable, str(SUPPORT / "blocking_worker.py"), str(ready), str(release)],
    )
    with blocked_run(worker, ready, release, op="diagnostic_box"):
        response = app.test_client().post("/api/diagnostics/box")
        assert response.status_code == 503
        assert response.get_json()["error"]["code"] == "worker_saturated"
    assert worker.gate.available == 1


# --------------------------------------------------------------------------- #
# Slot release on every path
# --------------------------------------------------------------------------- #


def test_capacity_released_after_success(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=OK_STUB)
    assert client.run("ping")["stub"] == "ok"
    assert client.run("ping")["stub"] == "ok"
    assert client.gate.available == 1


def test_capacity_released_after_worker_failure(tmp_path: Path) -> None:
    failing = WorkerClient(make_settings(tmp_path), command=CRASH_STUB)
    with pytest.raises(WorkerCrash):
        failing.run("ping")
    assert failing.gate.available == 1
    assert WorkerClient(make_settings(tmp_path), command=OK_STUB).run("ping")["stub"] == "ok"


def test_capacity_released_after_spawn_failure(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-executable.exe"
    broken = WorkerClient(make_settings(tmp_path), command=[str(missing)])
    with pytest.raises(WorkerCrash):
        broken.run("ping")
    assert broken.gate.available == 1
    assert broken.last_process is None
    assert WorkerClient(make_settings(tmp_path), command=OK_STUB).run("ping")["stub"] == "ok"


def test_capacity_released_after_timeout(tmp_path: Path) -> None:
    slow = WorkerClient(make_settings(tmp_path), command=SLEEPER)
    with pytest.raises(WorkerTimeout):
        slow.run("ping", timeout=1.0)
    assert slow.gate.available == 1
    assert WorkerClient(make_settings(tmp_path), command=OK_STUB).run("ping")["stub"] == "ok"


def test_capacity_released_after_rejected_request_does_not_leak(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=OK_STUB)
    client.gate.acquire()
    try:
        with pytest.raises(WorkerSaturated):
            client.run("ping")
    finally:
        client.gate.release()
    assert client.run("ping")["stub"] == "ok"
    assert client.gate.available == 1
