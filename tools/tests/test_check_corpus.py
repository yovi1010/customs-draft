import json
from collections.abc import Mapping
from pathlib import Path

from jsonschema import Draft202012Validator

from tools.check_corpus import load_schema, packet_errors, registry_mismatches

VALID = {
    "packet": "tr-valves-fca-pallets",
    "status": "draft",
    "split": "development",
    "declaration_date": "2026-10-01",
    "documents": [
        {"file": "invoice.pdf", "pages": "1-2", "type": "commercial_invoice"},
        {"file": "cmr.jpg", "type": "cmr"},
    ],
    "header": {
        "invoice_currency": "EUR",
        "invoice_total": "48320.00",
        "incoterm": "FCA",
        "gross_mass_kg": "1226",
        "packages_count": "10",
        "packages_kind": "PX",
        "country_of_dispatch": "TR",
    },
    "lines": [
        {
            "match": {"description_contains": "Ball valve"},
            "quantity": "240",
            "unit": "PCE",
            "net_mass_kg": "980.5",
            "amount": "18240.00",
            "commodity_code": "8481808190",
            "origin": "TR",
        }
    ],
    "findings": {"must": ["PKG-01", "INC-01"], "must_not": ["MASS-01"]},
    "ignore": ["header.declarant_eori"],
}


def validator() -> Draft202012Validator:
    return Draft202012Validator(load_schema(), format_checker=Draft202012Validator.FORMAT_CHECKER)


def write_packet(
    root: Path, expected: Mapping[str, object], name: str = "tr-valves-fca-pallets"
) -> Path:
    packet = root / name
    (packet / "files").mkdir(parents=True)
    for file in ("invoice.pdf", "cmr.jpg"):
        (packet / "files" / file).write_bytes(b"")
    (packet / "notes.md").write_text("notes")
    (packet / "expected.json").write_text(json.dumps(expected))
    return packet


def test_schema_fields_match_the_draft_registry() -> None:
    assert registry_mismatches(load_schema()) == []


def test_a_valid_packet_passes(tmp_path: Path) -> None:
    assert packet_errors(write_packet(tmp_path, VALID), validator()) == ([], [])


def test_values_must_be_normalised_strings(tmp_path: Path) -> None:
    bad = {**VALID, "header": {"gross_mass_kg": "1.226,00", "invoice_currency": "eur"}}
    errors, _ = packet_errors(write_packet(tmp_path, bad), validator())
    assert any("gross_mass_kg" in e for e in errors)
    assert any("invoice_currency" in e for e in errors)


def test_status_split_and_folder_name_are_checked(tmp_path: Path) -> None:
    bad = {**VALID, "status": "final", "split": "train"}
    errors, _ = packet_errors(write_packet(tmp_path, bad, name="other-name"), validator())
    joined = "\n".join(errors)
    assert "status" in joined
    assert "split" in joined
    assert "does not match the folder name" in joined


def test_unknown_fields_and_missing_files_fail(tmp_path: Path) -> None:
    bad = {
        **VALID,
        "header": {"supplier_brand": "ACME"},
        "documents": [{"file": "missing.pdf", "type": "cmr"}],
    }
    errors, _ = packet_errors(write_packet(tmp_path, bad), validator())
    joined = "\n".join(errors)
    assert "supplier_brand" in joined
    assert "missing.pdf" in joined


def test_absent_files_folder_is_only_a_warning(tmp_path: Path) -> None:
    packet = write_packet(tmp_path, VALID)
    for file in (packet / "files").iterdir():
        file.unlink()
    (packet / "files").rmdir()
    errors, warnings = packet_errors(packet, validator())
    assert errors == []
    assert warnings == ["tr-valves-fca-pallets: files/ not present (kept out of git)"]
