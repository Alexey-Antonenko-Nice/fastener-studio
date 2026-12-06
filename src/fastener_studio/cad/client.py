"""Bounded client for the isolated CAD worker subprocess.

One worker process per request, one request at a time per free slot. The parent
never imports CadQuery, never passes a client-supplied path to the worker, and
always reaps the process tree, including on timeout. Temporary job directories
are created and removed by the client, and the concurrency slot is released on
every exit path, including spawn failure.
"""

from __future__ import annotations

import hashlib
import logging
import os
import stat
import threading
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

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
        artifact_destination: Path | None = None,
        max_artifact_bytes: int | None = None,
        input_artifact: Path | None = None,
        preview_destination: Path | None = None,
        max_preview_bytes: int | None = None,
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
                # A preview request receives only an application-owned copy of a
                # verified cache artifact.  No caller-supplied path is forwarded
                # to the worker; the worker reads the fixed `artifact.step` name.
                if input_artifact is not None:
                    source = Path(input_artifact)
                    try:
                        if source.is_symlink() or not source.is_file():
                            raise WorkerProtocolError("Preview source artifact is not a regular file.")
                        if source.stat().st_size <= 0 or source.stat().st_size > protocol.MAX_STEP_ARTIFACT_BYTES:
                            raise WorkerProtocolError("Preview source artifact size is outside the accepted bounds.")
                        shutil.copyfile(source, job_dir / "artifact.step")
                    except WorkerProtocolError:
                        raise
                    except OSError as exc:
                        raise WorkerProtocolError("Preview source artifact could not be staged.") from exc
                result = self._run_in_job(op, payload, job_dir, effective_timeout)
                if op == "generate_fastener":
                    expected_id = (params or {}).get("request_id")
                    if result.get("request_id") != expected_id:
                        raise WorkerProtocolError("Worker response correlation identity does not match the request.")
                if artifact_destination is not None:
                    artifact = result.get("artifact")
                    if not isinstance(artifact, dict):
                        raise WorkerProtocolError("Worker result is missing artifact information.")
                    filename = artifact.get("filename")
                    if filename != "generated.step":
                        raise WorkerProtocolError("Worker returned an invalid fixed artifact filename.")
                    source = job_dir / filename
                    if source.is_symlink() or not source.is_file():
                        raise WorkerProtocolError("Worker artifact is not a regular file in the owned job directory.")
                    if source.resolve().parent != job_dir.resolve():
                        raise WorkerProtocolError("Worker artifact resolves outside the owned job directory.")
                    try:
                        mode = source.lstat().st_mode
                    except OSError as exc:
                        raise WorkerProtocolError("Worker artifact could not be inspected.") from exc
                    if not stat.S_ISREG(mode):
                        raise WorkerProtocolError("Worker artifact is not a regular file.")
                    artifact_bytes = artifact.get("bytes")
                    artifact_sha = artifact.get("sha256")
                    if not isinstance(artifact_bytes, int) or isinstance(artifact_bytes, bool) or artifact_bytes <= 0:
                        raise WorkerProtocolError("Worker artifact byte count is invalid.")
                    if not isinstance(artifact_sha, str) or len(artifact_sha) != 64:
                        raise WorkerProtocolError("Worker artifact SHA-256 is invalid.")
                    limit = protocol.MAX_STEP_ARTIFACT_BYTES if max_artifact_bytes is None else int(max_artifact_bytes)
                    if limit <= 0:
                        raise ValueError("max_artifact_bytes must be greater than zero")
                    actual_bytes = source.stat().st_size
                    if actual_bytes <= 0 or actual_bytes > limit:
                        raise WorkerProtocolError("Worker artifact size is outside the accepted bounds.")
                    if actual_bytes != artifact_bytes:
                        raise WorkerProtocolError("Worker artifact size does not match its metadata.")
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    if digest != artifact_sha:
                        raise WorkerProtocolError("Worker artifact SHA-256 does not match its metadata.")
                    destination = Path(artifact_destination)
                    try:
                        destination.parent.mkdir(parents=True, exist_ok=True)
                    except OSError as exc:
                        raise WorkerProtocolError("Artifact destination directory could not be created.") from exc
                    created = False
                    try:
                        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                        created = True
                        with os.fdopen(fd, "wb") as target, source.open("rb") as stream:
                            shutil.copyfileobj(stream, target, length=1024 * 1024)
                    except FileExistsError as exc:
                        raise WorkerProtocolError("Artifact destination already exists; refusing to overwrite.") from exc
                    except OSError as exc:
                        if created:
                            try:
                                destination.unlink(missing_ok=True)
                            except OSError:
                                pass
                        raise WorkerProtocolError("Artifact destination could not be published.") from exc
                    result = dict(result)
                    result["artifact"] = {**artifact, "path": str(destination)}
                if preview_destination is not None:
                    preview = result.get("preview")
                    if not isinstance(preview, dict):
                        raise WorkerProtocolError("Worker result is missing preview information.")
                    filename = preview.get("filename")
                    if filename != "preview.bin":
                        raise WorkerProtocolError("Worker returned an invalid fixed preview filename.")
                    source = job_dir / filename
                    if source.is_symlink() or not source.is_file():
                        raise WorkerProtocolError("Worker preview is not a regular file in the owned job directory.")
                    if source.resolve().parent != job_dir.resolve():
                        raise WorkerProtocolError("Worker preview resolves outside the owned job directory.")
                    preview_bytes = preview.get("bytes")
                    preview_sha = preview.get("sha256")
                    if not isinstance(preview_bytes, int) or isinstance(preview_bytes, bool) or preview_bytes <= 0:
                        raise WorkerProtocolError("Worker preview byte count is invalid.")
                    if not isinstance(preview_sha, str) or len(preview_sha) != 64:
                        raise WorkerProtocolError("Worker preview SHA-256 is invalid.")
                    limit = protocol.MAX_PREVIEW_ARTIFACT_BYTES if max_preview_bytes is None else int(max_preview_bytes)
                    if limit <= 0:
                        raise ValueError("max_preview_bytes must be greater than zero")
                    actual_bytes = source.stat().st_size
                    if actual_bytes <= 0 or actual_bytes > limit:
                        raise WorkerProtocolError("Worker preview size is outside the accepted bounds.")
                    if actual_bytes != preview_bytes:
                        raise WorkerProtocolError("Worker preview size does not match its metadata.")
                    if hashlib.sha256(source.read_bytes()).hexdigest() != preview_sha:
                        raise WorkerProtocolError("Worker preview SHA-256 does not match its metadata.")
                    destination = Path(preview_destination)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    try:
                        with os.fdopen(fd, "wb") as target, source.open("rb") as stream:
                            shutil.copyfileobj(stream, target, length=1024 * 1024)
                    except Exception:
                        destination.unlink(missing_ok=True)
                        raise
                    result = dict(result)
                    result["preview"] = {**preview, "path": str(destination)}
                return result
            finally:
                shutil.rmtree(job_dir, ignore_errors=True)

    def generate_fastener(
        self,
        resolved: Any,
        *,
        options: Mapping[str, Any] | None = None,
        request_id: str,
        trusted_development: bool = False,
        timeout: float | None = None,
        artifact_destination: Path | None = None,
        max_artifact_bytes: int | None = None,
    ) -> dict[str, Any]:
        from ..domain.wire import resolved_to_wire

        return self.run(
            "generate_fastener",
            timeout=timeout,
            params={
                "resolved": resolved_to_wire(resolved),
                "options": dict(options or {"thread_representation": "simplified"}),
                "request_id": request_id,
                "trusted_development": bool(trusted_development),
            },
            artifact_destination=artifact_destination,
            max_artifact_bytes=max_artifact_bytes,
        )

    def tessellate_artifact(
        self,
        source_artifact: Path,
        *,
        source_sha256: str,
        source_bytes: int,
        linear_deflection: float = protocol.PREVIEW_LINEAR_DEFLECTION_MM,
        angular_deflection: float = protocol.PREVIEW_ANGULAR_DEFLECTION_RAD,
        crease_angle_deg: float = protocol.PREVIEW_CREASE_ANGLE_DEG,
        timeout: float | None = None,
        preview_destination: Path | None = None,
        max_preview_bytes: int | None = None,
    ) -> dict[str, Any]:
        return self.run(
            "tessellate_artifact",
            timeout=timeout,
            params={
                "source_sha256": source_sha256,
                "source_bytes": int(source_bytes),
                "linear_deflection": float(linear_deflection),
                "angular_deflection": float(angular_deflection),
                "crease_angle_deg": float(crease_angle_deg),
            },
            input_artifact=source_artifact,
            preview_destination=preview_destination,
            max_preview_bytes=max_preview_bytes,
        )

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

    @staticmethod
    def _read_bounded(stream: Any, limit: int, sink: dict[str, Any]) -> None:
        data = bytearray()
        total = 0
        while True:
            try:
                chunk = stream.read(8192)
            except (OSError, ValueError):
                break
            if not chunk:
                break
            total += len(chunk)
            if len(data) < limit:
                data.extend(chunk[: limit - len(data)])
        sink["data"] = bytes(data)
        sink["total"] = total

    def _communicate_bounded(
        self, proc: subprocess.Popen[bytes], payload: bytes, timeout: float
    ) -> tuple[bytes, bytes, int, int]:
        out: dict[str, Any] = {"data": b"", "total": 0}
        err: dict[str, Any] = {"data": b"", "total": 0}

        def write_stdin() -> None:
            try:
                assert proc.stdin is not None
                proc.stdin.write(payload)
                proc.stdin.close()
            except (BrokenPipeError, OSError, ValueError):
                pass

        assert proc.stdout is not None and proc.stderr is not None
        readers = [
            threading.Thread(
                target=self._read_bounded,
                args=(proc.stdout, protocol.MAX_RESPONSE_BYTES, out),
                daemon=True,
            ),
            threading.Thread(
                target=self._read_bounded,
                args=(proc.stderr, protocol.MAX_STDERR_CAPTURE_BYTES, err),
                daemon=True,
            ),
        ]
        writer = threading.Thread(target=write_stdin, daemon=True)
        for thread in readers:
            thread.start()
        writer.start()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._stop(proc)
            raise WorkerTimeout(timeout) from None
        except BaseException:
            self._stop(proc)
            raise
        finally:
            writer.join(timeout=5)
            for thread in readers:
                thread.join(timeout=10)
        return out["data"], err["data"], int(out["total"]), int(err["total"])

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

        try:
            stdout, stderr, stdout_total, stderr_total = self._communicate_bounded(
                proc, payload, timeout
            )
        finally:
            # A worker that outlives its request is a defect, never a leftover.
            if proc.poll() is None:
                self._stop(proc)
        if stdout_total > protocol.MAX_RESPONSE_BYTES:
            raise WorkerProtocolError("CAD worker response exceeded the response size limit.")
        if stderr_total > protocol.MAX_STDERR_CAPTURE_BYTES:
            logger.warning(
                "CAD worker stderr exceeded capture limit (%s bytes); captured the first %s bytes.",
                stderr_total,
                len(stderr),
            )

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
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass
