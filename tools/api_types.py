"""Generate frontend API types from FastAPI's OpenAPI schema (never hand-written).

uv run poe api-types         # write frontend/src/api/generated/schema.ts
uv run poe api-types-check   # gate: fail if the committed file is stale
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docuai.api.app import create_app

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
TARGET = FRONTEND / "src" / "api" / "generated" / "schema.ts"


def generate(output: Path) -> None:
    npx = shutil.which("npx")
    if npx is None:
        raise SystemExit("npx not found on PATH; install Node.js 22+")
    with tempfile.TemporaryDirectory() as tmp:
        schema = Path(tmp) / "openapi.json"
        schema.write_text(json.dumps(create_app().openapi(), indent=2, sort_keys=True))
        subprocess.run(
            [npx, "--no-install", "openapi-typescript", str(schema), "-o", str(output)],
            cwd=FRONTEND,
            check=True,
            capture_output=True,
        )


def main(argv: list[str]) -> int:
    if "--check" not in argv:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        generate(TARGET)
        print(f"wrote {TARGET.relative_to(ROOT)}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "schema.ts"
        generate(fresh)
        current = TARGET.read_text(encoding="utf-8") if TARGET.is_file() else ""
        if fresh.read_text(encoding="utf-8") != current:
            print("api types are stale: run `uv run poe api-types` and commit the result")
            return 1
    print("api-types: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
