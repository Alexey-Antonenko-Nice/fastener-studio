"""Bounded client for the isolated CAD worker subprocess.

One worker process per request, one request at a time per free slot. The parent
never imports CadQuery, never passes a client-supplied path to the worker, and
always reaps the process tree, including on timeout. Temporary job directories
are created and removed by the client, and the concurrency slot is released on
every exit path, including spawn failure.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

from ..config import Settings
from ..domain.errors import ApiError
from . import protocol
from .concurrency import WorkerGate, get_process_gate

logger = logging.getLogger(__name__)

CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
STDERR_LOG_TAIL = 800


class WorkerError(ApiError):
    """The CAD worker could not serve the request."""

    status = 503
    code = "worker_unavailable"


class WorkerTimeout(WorkerError):
    code = "worker_timeout"

    def __init__(self, timeout_seconds: float) -> None:
        super().__init__(
            f"The CAD worker did not finish within {timeout_seconds:g} s and was stopped.",
            details={"timeout_seconds": float(timeout_seconds)},
        )


class WorkerCrash(WorkerError):
    code = "worker_crashed"


class WorkerProtocolError(WorkerError):
    code = "worker_protocol_error"
    status = 502


class WorkerOperationError(WorkerError):
    """The worker ran and reported a structured failure."""

    status = 422

    def __init__(self, message: str, *, code: str = "worker_failed") -> None:
        super().__init__(message, code=code)


class WorkerClient:
    """Run worker operations with a hard timeout and guaranteed cleanup."""

    def __init__(
        self,
        settings: Settings,
        *,
        python_executable: str | os.PathLike[str] | None = None,
        command: Sequence[str] | Callable[[Path], Sequence[str]] | None = None,
        gate: WorkerGate | None = None,
    ) -> None:
        self._settings = settings
        self._python = str(python_executable or sys.executable)
        self._command = command
        self._gate = gate or get_process_gate(settings.max_concurrent_workers)
        #: Last process started by this client; exposed for diagnostics and tests.
        self.last_process: subprocess.Popen[bytes] | None = None

    @property
    def gate(self) -> WorkerGate:
        """The concurrency gate shared by every CAD operation in this process."""

        return self._gate

    def ping(self, *, timeout: float | None = None) -> dict[str, Any]:
        return self.run("ping", timeout=timeout)

    def run(
        self,
        op: str,
        *,
        timeout: float | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        effective_timeout = (
            self._settings.worker_timeout_seconds if timeout is None else float(timeout)
        )
        if effective_timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        try:
            payload = protocol.encode_request(op, params)
        except protocol.WorkerRequestError as exc:
            raise WorkerProtocolError(str(exc)) from exc

        # The slot is taken before any directory or process is created, so a
        # saturated request cannot produce a worker, and it is released after
        # the job directory has been removed.
        with self._gate.slot():
            job_root = str(self._settings.job_root) if self._settings.job_root else None
            job_dir = Path(tempfile.mkdtemp(prefix="fastener-studio-job-", dir=job_root))
            try:
                return self._run_in_job(op, payload, job_dir, effective_timeout)
            finally:
                shutil.rmtree(job_dir, ignore_errors=True)

    # -- internals ---------------------------------------------------------

    def _argv(self, job_dir: Path) -> list[str]:
        if self._command is not None:
            command = self._command(job_dir) if callable(self._command) else self._command
            return [str(part) for part in command]
        return [
            self._python,
            "-m",
            "fastener_studio.cad.worker",
            "--work-dir",
            str(job_dir),
        ]

    def _run_in_job(
        self, op: str, payload: bytes, job_dir: Path, timeout: float
    ) -> dict[str, Any]:
        argv = self._argv(job_dir)
        # Pin the worker to the same source tree as the client, so a source
        # checkout behaves identically with or without an editable install.
        source_root = str(Path(__file__).resolve().parents[2])
        existing_path = os.environ.get("PYTHONPATH", "")
        env = {
            **os.environ,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTHONPATH": os.pathsep.join(
                part for part in (source_root, existing_path) if part
            ),
        }
        popen_kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "cwd": str(job_dir),
            "env": env,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        try:
            proc = subprocess.Popen(argv, **popen_kwargs)
        except OSError as exc:
            raise WorkerCrash(
                f"The CAD worker could not be started: {exc.strerror or 'unknown error'}."
            ) from exc
        self.last_process = proc

        stdout = b""
        stderr = b""
        try:
            try:
                stdout, stderr = proc.communicate(payload, timeout=timeout)
            except subprocess.TimeoutExpired:
                self._stop(proc)
                raise WorkerTimeout(timeout) from None
            except BaseException:
                self._stop(proc)
                raise
        finally:
            # A worker that outlives its request is a defect, never a leftover.
            if proc.poll() is None:
                self._stop(proc)

        if stderr.strip():
            logger.info(
                "CAD worker stderr: %s",
                stderr.decode("utf-8", errors="replace")[-STDERR_LOG_TAIL:],
            )

        if not stdout.strip():
            raise WorkerCrash(
                f"The CAD worker exited with code {proc.returncode} without a response."
            )

        try:
            envelope = protocol.parse_response(stdout, op)
        except protocol.ProtocolViolation as exc:
            raise WorkerProtocolError(f"{exc} (exit code {proc.returncode}).") from exc

        if not envelope["ok"]:
            error = envelope["error"]
            raise WorkerOperationError(error["message"], code=error["code"])
        return envelope["result"]

    @staticmethod
    def _stop(proc: subprocess.Popen[bytes]) -> None:
        if proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=15,
                )
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("Could not kill the CAD worker process tree: %s", exc)
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            logger.error("CAD worker pid %s did not exit after being killed.", proc.pid)
        try:
            proc.communicate(timeout=5)
        except (subprocess.SubprocessError, ValueError, OSError):
            pass
