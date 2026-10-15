"""Gate: no source file may exceed MAX_LINES lines (CLAUDE.md rule 7).

Checks every tracked or new (not ignored) file with a source extension.
Generated files are excluded by path prefix.
"""

import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

MAX_LINES = 500
SOURCE_SUFFIXES = frozenset(
    {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".css", ".yaml", ".yml", ".sql", ".html"}
)
GENERATED_PREFIXES = ("frontend/src/api/generated/",)


def repo_files(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


def is_checked(path: str) -> bool:
    return Path(path).suffix in SOURCE_SUFFIXES and not path.startswith(GENERATED_PREFIXES)


def oversized(
    root: Path, paths: Iterable[str], max_lines: int = MAX_LINES
) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    for path in paths:
        full = root / path
        if not is_checked(path) or not full.is_file():
            continue
        with full.open("rb") as handle:
            count = sum(1 for _ in handle)
        if count > max_lines:
            found.append((path, count))
    return found


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    found = oversized(root, repo_files(root))
    for path, count in found:
        print(f"{path}: {count} lines (max {MAX_LINES})")
    if found:
        return 1
    print(f"file-size: ok (max {MAX_LINES} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
