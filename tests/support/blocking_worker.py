"""Deterministic blocking worker stub.

Blocks until the release file appears, then reports a valid success envelope for
whatever operation the client requested. Readiness and release are signalled with
files rather than sleeps, so concurrency tests are deterministic.

Usage: python blocking_worker.py <ready-file> <release-file>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

WAIT_LIMIT_SECONDS = 120.0


def main() -> int:
    request = json.loads(sys.stdin.read() or "{}")
    op = request.get("op", "ping")
    ready = Path(sys.argv[1])
    release = Path(sys.argv[2])

    ready.write_text("ready", encoding="utf-8")
    deadline = time.monotonic() + WAIT_LIMIT_SECONDS
    while not release.exists():
        if time.monotonic() > deadline:
            return 3
        time.sleep(0.01)

    print(
        json.dumps(
            {"protocol": 1, "ok": True, "op": op, "result": {"stub": "released"}}
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
