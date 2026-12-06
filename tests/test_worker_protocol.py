"""Worker wire protocol and CLI rejection paths (no CadQuery required)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fastener_studio.cad import protocol

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"


def _worker_env() -> dict[str, str]:
    existing = os.environ.get("PYTHONPATH", "")
    return {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(part for part in (str(SRC), existing) if part),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def run_worker(stdin: bytes, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "fastener_studio.cad.worker", *args],
        input=stdin,
        capture_output=True,
        timeout=120,
        env=_worker_env(),
        cwd=str(cwd) if cwd is not None else None,
    )


def test_request_roundtrip() -> None:
    raw = protocol.encode_request("ping")
    assert protocol.decode_request(raw) == ("ping", {})


def test_unknown_operation_is_rejected_on_encode() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.encode_request("run_shell")


def test_unknown_parameters_are_rejected_on_encode() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.encode_request("diagnostic_box", {"size_mm": [40, 20, 10]})


def test_decoder_rejects_unknown_parameters() -> None:
    raw = b'{"protocol":1,"op":"ping","params":{"work_dir":"C:/"}}'
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(raw)


def test_decoder_rejects_wrong_protocol_version() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(b'{"protocol":2,"op":"ping","params":{}}')


def test_decoder_rejects_oversized_request() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(b"{" + b" " * protocol.MAX_REQUEST_BYTES)


def test_decoder_rejects_non_utf8() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(b"\xff\xfe\x00")


def test_decoder_rejects_non_object_json() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(b"[]")


def test_decoder_rejects_unknown_fields() -> None:
    with pytest.raises(protocol.WorkerRequestError):
        protocol.decode_request(b'{"protocol":1,"op":"ping","params":{},"admin":true}')


def test_response_parser_accepts_success() -> None:
    envelope = protocol.ok_response("ping", {"cadquery": "2.8.0"})
    parsed = protocol.parse_response(json.dumps(envelope).encode(), "ping")
    assert parsed["result"]["cadquery"] == "2.8.0"


def test_response_parser_accepts_error() -> None:
    envelope = protocol.error_response("worker_failure", "boom")
    parsed = protocol.parse_response(json.dumps(envelope).encode(), "unknown")
    assert parsed["error"]["code"] == "worker_failure"


def test_response_parser_rejects_mismatched_operation() -> None:
    envelope = protocol.ok_response("ping", {})
    with pytest.raises(protocol.ProtocolViolation):
        protocol.parse_response(json.dumps(envelope).encode(), "diagnostic_box")


def test_response_parser_rejects_missing_result() -> None:
    raw = json.dumps({"protocol": 1, "ok": True, "op": "ping"}).encode()
    with pytest.raises(protocol.ProtocolViolation):
        protocol.parse_response(raw, "ping")


def test_response_parser_rejects_malformed_error() -> None:
    raw = json.dumps({"protocol": 1, "ok": False, "op": "ping", "error": {}}).encode()
    with pytest.raises(protocol.ProtocolViolation):
        protocol.parse_response(raw, "ping")


def test_cli_rejects_invalid_json(tmp_path: Path) -> None:
    result = run_worker(b"{oops", "--work-dir", str(tmp_path))
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "invalid_request"


def test_cli_rejects_unknown_operation(tmp_path: Path) -> None:
    result = run_worker(
        b'{"protocol":1,"op":"run_shell","params":{}}', "--work-dir", str(tmp_path)
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["error"]["code"] == "invalid_request"


def test_cli_rejects_empty_request(tmp_path: Path) -> None:
    result = run_worker(b"", "--work-dir", str(tmp_path))
    assert result.returncode == 2
    assert json.loads(result.stdout)["error"]["code"] == "invalid_request"


def test_cli_rejects_extra_fields(tmp_path: Path) -> None:
    result = run_worker(
        b'{"protocol":1,"op":"ping","params":{},"shell":"whoami"}',
        "--work-dir",
        str(tmp_path),
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["error"]["code"] == "invalid_request"


def test_cli_requires_work_directory() -> None:
    result = run_worker(b"{}")
    assert result.returncode == 2
    assert b"--work-dir" in result.stderr


def test_cli_rejects_missing_work_directory(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    result = run_worker(b"{}", "--work-dir", str(missing))
    assert result.returncode == 2
    assert b"work directory does not exist" in result.stderr


def test_tessellate_artifact_operation_is_fixed_and_bounded() -> None:
    params = {
        "source_sha256": "a" * 64,
        "source_bytes": 123,
        "linear_deflection": 0.02,
        "angular_deflection": 0.2,
        "crease_angle_deg": 35,
    }
    raw = protocol.encode_request("tessellate_artifact", params)
    op, decoded = protocol.decode_request(raw)
    assert op == "tessellate_artifact"
    assert decoded == params
    with pytest.raises(protocol.WorkerRequestError):
        protocol.encode_request("tessellate_artifact", {**params, "path": "anything"})
