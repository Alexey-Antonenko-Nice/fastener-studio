"""Worker stub that spawns a descendant process and records both PIDs.

Used to prove that a worker timeout terminates the whole process tree, not only
the direct child. The descendant is a plain child process, so it belongs to the
worker's process group / child list until the tree is killed.

Usage: python process_tree.py <pid-file>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main() -> int:
    pid_file = Path(sys.argv[1])
    descendant = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    pid_file.write_text(
        json.dumps({"pid": os.getpid(), "descendant_pid": descendant.pid}),
        encoding="utf-8",
    )
    print(json.dumps({"status": "running"}), flush=True)
    time.sleep(300)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
