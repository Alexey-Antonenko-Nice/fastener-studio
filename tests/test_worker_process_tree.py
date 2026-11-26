"""Worker timeout and process-tree termination on Windows and POSIX.

The worker stand-in spawns a descendant process and records both PIDs, so the
test can prove that a timeout removes the whole tree rather than only the direct
child. No CadQuery is involved.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from fastener_studio.cad.client import WorkerClient, WorkerTimeout
from fastener_studio.config import Settings
from support.processes import kill_pid_tree, pid_alive, wait_until

SUPPORT = Path(__file__).resolve().parent / "support"
TREE_HELPER = SUPPORT / "process_tree.py"
OK_STUB = [
    sys.executable,
    "-c",
    (
        "import json,sys;r=json.loads(sys.stdin.read() or '{}');"
        "print(json.dumps({'protocol':1,'ok':True,'op':r.get('op','ping'),"
        "'result':{'stub':'ok'}}))"
    ),
]
WORKER_TIMEOUT_SECONDS = 4.0


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = {
        "environment": "test",
        "job_root": tmp_path,
        "worker_timeout_seconds": 10.0,
        "worker_probe_timeout_seconds": 10.0,
    }
    values.update(overrides)
    return Settings(**values)


def run_tree_worker(client: WorkerClient, pid_file: Path) -> tuple[dict, dict, float]:
    """Start a tree-spawning worker, wait until it is recorded, then wait for the timeout.

    Always cleans up: if an assertion fails, both known PIDs are killed.
    """

    outcome: dict[str, object] = {}
    pids: dict[str, int] = {}

    def target() -> None:
        try:
            outcome["result"] = client.run("ping", timeout=WORKER_TIMEOUT_SECONDS)
        except BaseException as exc:  # noqa: BLE001 - asserted by the caller
            outcome["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    started = time.monotonic()
    thread.start()
    try:
        if not wait_until(pid_file.exists, timeout=30):
            raise AssertionError("the process-tree worker did not start")
        pids = json.loads(pid_file.read_text(encoding="utf-8"))
        thread.join(timeout=90)
        if thread.is_alive():
            raise AssertionError("the worker client did not return after its timeout")
        return pids, outcome, time.monotonic() - started
    finally:
        if thread.is_alive() and client.last_process is not None:
            kill_pid_tree(client.last_process.pid)
        for pid in pids.values():
            kill_pid_tree(int(pid))


def test_timeout_terminates_worker_and_descendant(tmp_path: Path) -> None:
    pid_file = tmp_path / "pids.json"
    client = WorkerClient(
        make_settings(tmp_path),
        command=[sys.executable, str(TREE_HELPER), str(pid_file)],
    )

    pids, outcome, elapsed = run_tree_worker(client, pid_file)

    assert isinstance(outcome.get("error"), WorkerTimeout)
    assert elapsed < 60, "timeout cleanup must stay bounded"
    assert wait_until(lambda: not pid_alive(pids["pid"]), timeout=15), "worker survived"
    assert wait_until(
        lambda: not pid_alive(pids["descendant_pid"]), timeout=15
    ), "descendant process survived the worker timeout"
    assert client.last_process is not None and client.last_process.poll() is not None
    assert client.gate.available == 1, "capacity was not restored after the timeout"


def test_unrelated_process_survives_tree_termination(tmp_path: Path) -> None:
    pid_file = tmp_path / "pids.json"
    bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        assert wait_until(lambda: pid_alive(bystander.pid), timeout=15)
        client = WorkerClient(
            make_settings(tmp_path),
            command=[sys.executable, str(TREE_HELPER), str(pid_file)],
        )
        pids, outcome, _ = run_tree_worker(client, pid_file)

        assert isinstance(outcome.get("error"), WorkerTimeout)
        assert not pid_alive(pids["pid"])
        assert not pid_alive(pids["descendant_pid"])
        assert pid_alive(bystander.pid), "an unrelated process was terminated"
    finally:
        bystander.kill()
        bystander.wait(timeout=30)


def test_job_directories_are_removed_after_tree_kill(tmp_path: Path) -> None:
    pid_file = tmp_path / "pids.json"
    client = WorkerClient(
        make_settings(tmp_path),
        command=[sys.executable, str(TREE_HELPER), str(pid_file)],
    )

    run_tree_worker(client, pid_file)

    leftover_directories = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert leftover_directories == []


def test_successful_request_after_timeout(tmp_path: Path) -> None:
    pid_file = tmp_path / "pids.json"
    slow = WorkerClient(
        make_settings(tmp_path),
        command=[sys.executable, str(TREE_HELPER), str(pid_file)],
    )
    _, outcome, _ = run_tree_worker(slow, pid_file)
    assert isinstance(outcome.get("error"), WorkerTimeout)

    healthy = WorkerClient(make_settings(tmp_path), command=OK_STUB)
    assert healthy.run("ping")["stub"] == "ok"
    assert healthy.gate.available == 1
