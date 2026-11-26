"""Worker client behaviour: success, crash, protocol violation, timeout, cleanup.

These tests replace the CadQuery worker with tiny Python programs, so they run in
milliseconds and never load the kernel.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from fastener_studio.cad.client import (
    WorkerClient,
    WorkerCrash,
    WorkerOperationError,
    WorkerProtocolError,
    WorkerTimeout,
)
from fastener_studio.config import Settings

STUB_OK = [
    sys.executable,
    "-c",
    (
        "import json,os,sys;sys.stdin.read();"
        "print(json.dumps({'protocol':1,'ok':True,'op':'ping',"
        "'result':{'cwd':os.getcwd()}}))"
    ),
]

SLEEPER = [
    sys.executable,
    "-c",
    "import os,sys,time;print(os.getpid(),flush=True);time.sleep(60)",
]

CRASH = [sys.executable, "-c", "import sys;sys.stderr.write('boom');sys.exit(3)"]

NOT_JSON = [sys.executable, "-c", "print('not json')"]

ERROR_ENVELOPE = [
    sys.executable,
    "-c",
    (
        "import json,sys;sys.stdin.read();"
        "print(json.dumps({'protocol':1,'ok':False,'op':'ping',"
        "'error':{'code':'worker_failure','message':'kernel said no'}}))"
    ),
]


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        job_root=tmp_path,
        worker_timeout_seconds=5.0,
        worker_probe_timeout_seconds=5.0,
    )


def process_exists(pid: int) -> bool:
    if os.name == "nt":
        completed = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return str(pid) in completed.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_success_returns_result_and_cleans_job_directory(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=STUB_OK)
    result = client.run("ping")

    job_dir = Path(result["cwd"])
    assert job_dir.parent == tmp_path
    assert not job_dir.exists()
    assert list(tmp_path.iterdir()) == []


def test_timeout_kills_the_worker_and_cleans_up(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=SLEEPER)
    started = time.monotonic()
    with pytest.raises(WorkerTimeout) as caught:
        client.run("ping", timeout=1.5)
    elapsed = time.monotonic() - started

    assert elapsed < 25
    assert caught.value.status == 503
    assert caught.value.code == "worker_timeout"

    process = client.last_process
    assert process is not None
    assert process.poll() is not None
    assert not process_exists(process.pid)
    assert list(tmp_path.iterdir()) == []


def test_crash_is_reported_as_worker_crash(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=CRASH)
    with pytest.raises(WorkerCrash) as caught:
        client.run("ping")
    assert caught.value.code == "worker_crashed"
    assert "3" in caught.value.message
    assert list(tmp_path.iterdir()) == []


def test_non_json_output_is_a_protocol_error(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=NOT_JSON)
    with pytest.raises(WorkerProtocolError) as caught:
        client.run("ping")
    assert caught.value.code == "worker_protocol_error"


def test_worker_reported_error_is_a_worker_operation_error(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=ERROR_ENVELOPE)
    with pytest.raises(WorkerOperationError) as caught:
        client.run("ping")
    assert caught.value.code == "worker_failure"
    assert caught.value.status == 422
    assert caught.value.message == "kernel said no"


def test_unknown_operation_is_rejected_before_spawning(tmp_path: Path) -> None:
    client = WorkerClient(make_settings(tmp_path), command=STUB_OK)
    with pytest.raises(WorkerProtocolError):
        client.run("run_shell")
    assert client.last_process is None
    assert list(tmp_path.iterdir()) == []
