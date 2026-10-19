"""Copy the labels the exports print from the frontend catalogues (the single source).

    uv run poe export-labels          # write backend/src/docuai/export/labels.json
    uv run poe export-labels-check    # gate: the copy matches the catalogues

The Excel and PDF exports run in the backend, which has no i18n catalogue of its own;
they read this generated copy (bg + en), so a label is translated once, in the frontend.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOGUES = ROOT / "frontend" / "src" / "i18n"
TARGET = ROOT / "backend" / "src" / "docuai" / "export" / "labels.json"
LOCALES = ("bg", "en")
PREFIXES = (
    "field.", "document.type.", "document.page", "status.", "severity.", "export.", "preparation.",
)  # fmt: skip


def wanted(key: str) -> bool:
    return key.startswith(PREFIXES) or (
        key.startswith("workspace.finding.") and key.endswith(".title")
    )


def labels() -> str:
    found: dict[str, dict[str, str]] = {}
    for locale in LOCALES:
        catalogue = json.loads((CATALOGUES / f"{locale}.json").read_text(encoding="utf-8"))
        found[locale] = {key: value for key, value in sorted(catalogue.items()) if wanted(key)}
    return json.dumps(found, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    expected = labels()
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.is_file() else ""
        if current != expected:
            print("export labels are stale: run `uv run poe export-labels` and commit the result")
            return 1
        print("export labels: ok")
        return 0
    TARGET.write_text(expected, encoding="utf-8", newline="\n")
    print(f"wrote {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
