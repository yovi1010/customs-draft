"""Gate: `re` may only be imported in core/validators and in number parsing (CLAUDE.md rule 10).

Uses the AST, so `import re`, `import re as x`, `from re import ...` and the
third-party `regex` module are all caught, whatever the formatting.
"""

import ast
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

FORBIDDEN_MODULES = frozenset({"re", "regex"})
ALLOWED_PREFIXES = (
    "backend/src/docuai/core/validators/",
    "backend/src/docuai/core/numbers.py",
)


def python_files(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


def regex_imports(source: str) -> list[int]:
    """Return the line numbers that import a forbidden module."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
        else:
            continue
        if FORBIDDEN_MODULES.intersection(names):
            lines.append(node.lineno)
    return lines


def violations(root: Path, paths: Iterable[str]) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    for path in paths:
        full = root / path
        if path.startswith(ALLOWED_PREFIXES) or not full.is_file():
            continue
        found.extend((path, line) for line in regex_imports(full.read_text(encoding="utf-8")))
    return found


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    found = violations(root, python_files(root))
    for path, line in found:
        print(f"{path}:{line}: regex import outside core/validators and number parsing")
    if found:
        return 1
    print("no-regex: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
