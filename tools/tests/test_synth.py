"""The synthetic packet generator: reproducible files and an expected draft by precedence."""

from decimal import Decimal
from pathlib import Path

import yaml

from tools.synth.expected import expected
from tools.synth.render import number, render_files
from tools.synth.spec import PacketSpec

SPECS = Path(__file__).resolve().parents[2] / "corpus" / "synthetic" / "specs"


def spec(name: str) -> PacketSpec:
    return PacketSpec.model_validate(yaml.safe_load((SPECS / f"{name}.yaml").read_text("utf-8")))


def test_numbers_follow_the_documents_format() -> None:
    assert number(Decimal("18240"), ".") == "18,240.00"
    assert number(Decimal("18240"), ",") == "18.240,00"


def test_rendering_is_reproducible_including_scans() -> None:
    packet = spec("syn-scan-cmr")
    assert render_files(packet) == render_files(packet)


def test_expected_follows_precedence_and_overrides() -> None:
    mismatch = expected(spec("syn-mass-disagree"))
    assert mismatch.header["gross_mass_kg"] == "3570"  # the packing list ranks first
    origin = expected(spec("syn-origin-mismatch"))
    assert {line.fields()["origin"] for line in origin.lines} == {"DE"}
    credit = expected(spec("syn-credit-note"))
    amounts = [Decimal(line.fields()["amount"]) for line in credit.lines]
    assert sum(amounts) == Decimal("48320.00") - Decimal("483.20")


def test_merged_documents_are_pages_of_one_file() -> None:
    files = render_files(spec("syn-merged-pdf"))
    assert sorted(files) == ["01-documents.pdf", "04-freight-invoice.pdf"]
    pages = [d.pages for d in expected(spec("syn-merged-pdf")).documents]
    assert pages == ["1", "2", "3", "1"]
