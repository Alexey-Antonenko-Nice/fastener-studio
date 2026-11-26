"""Shared test fixtures.

Infrastructure tests never touch CadQuery: they inject ``StubWorker`` in place of
the subprocess client. Tests that need the real kernel are marked ``cad``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from fastener_studio.app import create_app  # noqa: E402
from fastener_studio.cad.concurrency import reset_process_gate  # noqa: E402
from fastener_studio.config import Settings  # noqa: E402

PING_RESULT = {
    "operation": "ping",
    "protocol_version": 1,
    "python": "3.13.7",
    "cadquery": "2.8.0",
    "ocp": "7.9.3.1.1",
}


class StubWorker:
    """Duck-typed WorkerClient: records calls, returns a canned payload or raises."""

    def __init__(self, result: dict | None = None, error: BaseException | None = None) -> None:
        self.result = dict(result) if result is not None else dict(PING_RESULT)
        self.error = error
        self.calls: list[tuple[str, float | None]] = []

    def ping(self, *, timeout: float | None = None) -> dict:
        self.calls.append(("ping", timeout))
        return self._respond()

    def run(self, op: str, *, timeout: float | None = None, params: dict | None = None) -> dict:
        self.calls.append((op, timeout))
        return self._respond()

    def _respond(self) -> dict:
        if self.error is not None:
            raise self.error
        return dict(self.result)


@pytest.fixture(autouse=True)
def isolated_worker_gate():
    """Give every test a fresh process-wide worker gate.

    A test that leaks a slot cannot poison later tests; each test is also
    responsible for terminating the processes it starts.
    """

    reset_process_gate()
    yield
    reset_process_gate()


@pytest.fixture
def stub_worker() -> StubWorker:
    return StubWorker()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        job_root=tmp_path,
        worker_timeout_seconds=10.0,
        worker_probe_timeout_seconds=10.0,
    )


@pytest.fixture
def app(settings: Settings, stub_worker: StubWorker):
    return create_app(settings, stub_worker)


@pytest.fixture
def client(app):
    return app.test_client()
