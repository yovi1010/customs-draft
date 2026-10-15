"""Run an npm command in frontend/ (poe cannot spawn npm.cmd directly on Windows)."""

import shutil
import subprocess
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def main(args: list[str]) -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm not found on PATH; install Node.js 22+", file=sys.stderr)
        return 127
    return subprocess.run([npm, *args], cwd=FRONTEND, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
