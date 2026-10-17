"""Gate: every corpus packet has a schema-valid expected.json (docs/test-packets.md).

Beyond the JSON Schema it checks that the packet id matches its folder, that the
schema's field names match the draft field registry, and that listed files exist
when the (git-ignored, not yet anonymised) files/ folder is present.
"""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from docuai.draft.document_types import load_document_types
from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
SCHEMA_PATH = CORPUS / "expected.schema.json"
LINE_MATCHERS = {"match"}


def load_schema() -> dict[str, object]:
    schema: dict[str, object] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def _property_names(schema: object, *path: str) -> set[str]:
    node = schema
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return set()
        node = node[key]
    return {str(name) for name in node} if isinstance(node, dict) else set()


def registry_mismatches(schema: dict[str, object]) -> list[str]:
    """Schema field names must equal the draft registry names."""
    header_props = _property_names(schema, "properties", "header", "properties")
    line_props = _property_names(schema, "properties", "lines", "items", "properties")
    errors: list[str] = []
    for scope, in_schema, in_registry in (
        ("header", header_props, {f.name for f in HEADER_FIELDS}),
        ("lines", line_props - LINE_MATCHERS, {f.name for f in LINE_FIELDS}),
    ):
        if in_schema != in_registry:
            errors.append(
                f"schema {scope} fields differ from the registry: "
                f"only in schema {sorted(in_schema - in_registry)}, "
                f"only in registry {sorted(in_registry - in_schema)}"
            )
    return errors


def packet_errors(packet_dir: Path, validator: Draft202012Validator) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for one packet folder."""
    expected_path = packet_dir / "expected.json"
    if not expected_path.is_file():
        return [f"{packet_dir.name}: missing expected.json"], []
    try:
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{packet_dir.name}: expected.json is not valid JSON ({exc})"], []
    errors = [
        f"{packet_dir.name}: {'/'.join(str(p) for p in error.absolute_path) or '(root)'}: "
        f"{error.message}"
        for error in sorted(validator.iter_errors(expected), key=lambda e: list(e.absolute_path))
    ]
    warnings: list[str] = []
    if isinstance(expected, dict):
        if expected.get("packet") != packet_dir.name:
            errors.append(f"{packet_dir.name}: packet id does not match the folder name")
        if not (packet_dir / "notes.md").is_file():
            errors.append(f"{packet_dir.name}: missing notes.md")
        known = load_document_types()
        for document in expected.get("documents", []):
            doc_type = document.get("type") if isinstance(document, dict) else None
            if isinstance(doc_type, str) and not known.known(doc_type):
                errors.append(f"{packet_dir.name}: document type {doc_type!r} is not registered")
        files_dir = packet_dir / "files"
        if not files_dir.is_dir():
            warnings.append(f"{packet_dir.name}: files/ not present (kept out of git)")
        else:
            for document in expected.get("documents", []):
                name = document.get("file") if isinstance(document, dict) else None
                if isinstance(name, str) and not (files_dir / name).is_file():
                    errors.append(f"{packet_dir.name}: listed file not in files/: {name}")
    return errors, warnings


def main() -> int:
    schema = load_schema()
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = registry_mismatches(schema)
    warnings: list[str] = []
    packets = sorted(
        p
        for root in (CORPUS / "packets", CORPUS / "synthetic" / "packets")
        for p in root.glob("*")
        if p.is_dir()
    )
    for packet_dir in packets:
        packet_errs, packet_warns = packet_errors(packet_dir, validator)
        errors += packet_errs
        warnings += packet_warns
    for warning in warnings:
        print(f"warning: {warning}")
    for error in errors:
        print(f"error: {error}")
    if errors:
        return 1
    print(f"corpus: ok ({len(packets)} packets)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
