import json
from decimal import Decimal
from pathlib import Path

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import RecordingMode
from docuai.core.settings import get_settings
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.projection.project import ProjectionInputs, project
from tools.corpus import regressions, run_corpus
from tools.corpus_score import ExpectedPacket, PacketScore, RunDocument, score
from tools.corpus_xml import xml_problems

EXPECTED = {
    "packet": "tr-valves-road-2024",
    "status": "draft",
    "split": "development",
    "documents": [
        {"file": "invoice.pdf", "pages": "1-2", "type": "commercial_invoice"},
        {"file": "invoice.pdf", "pages": "3", "type": "packing_list"},
        {"file": "cmr.pdf", "type": "cmr"},
    ],
    "header": {"invoice_currency": "EUR", "invoice_total": "2000.00", "incoterm": "FCA"},
    "lines": [
        {"match": {"description_contains": "gate valve"}, "amount": "800.00", "origin": "TR",
         "commodity_code": "8481808190"},
        {"match": {"description_contains": "Ball"}, "amount": "1200.00",
         "commodity_code": "8481808199"},
        {"match": {"description_contains": "Not on the invoice"}, "amount": "5.00"},
    ],
    "findings": {"must": ["VAL-01"], "must_not": ["MASS-02"]},
    "ignore": ["header.declarant_eori"],
}  # fmt: skip

OBSERVATIONS = (
    obs("inv", "header.invoice_currency", "eur"),
    obs("inv", "header.invoice_total", "2.000,00"),
    obs("inv", "row.description", "Ball valve DN50", row_number=1),
    obs("inv", "row.amount", "1.200,00", row_number=1),
    obs("inv", "row.commodity_code", "8481 80 81 90", row_number=1),
    obs("inv", "row.description", "Gate valve DN80", row_number=2),
    obs("inv", "row.amount", "800,00", row_number=2),
    obs("inv", "row.origin", "Türkiye", row_number=2),
    obs("inv", "row.commodity_code", "8481 80 81 90", row_number=2),
)


def state() -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"),),
            observations=OBSERVATIONS,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_scoring_matches_lines_by_description_and_normalises_values() -> None:
    result = score(ExpectedPacket.model_validate(EXPECTED), state())
    # header: currency + total right, incoterm missing
    # lines: 800 + TR right, 1200 right, 5.00 missing (no such line)
    assert (result.field_correct, result.field_total) == (5, 7)
    assert result.field_accuracy == Decimal("0.714")
    assert "header.incoterm: expected FCA, got None" in result.misses
    assert "lines[3].amount: expected 5.00, got None" in result.misses


def test_hs_codes_are_scored_separately_at_three_depths() -> None:
    hs = score(ExpectedPacket.model_validate(EXPECTED), state()).hs
    assert (hs.total, hs.exact10, hs.prefix8, hs.prefix6) == (2, 1, 2, 2)


def test_finding_recall_and_precision() -> None:
    result = score(ExpectedPacket.model_validate(EXPECTED), state())
    assert result.finding_recall == Decimal(0)  # VAL-01 not raised: lines add up
    assert "finding VAL-01 not raised" in result.misses
    assert result.finding_precision == Decimal(1)  # DOC-01 and PTY-01 raised; none forbidden


def test_a_drop_below_the_baseline_is_a_regression() -> None:
    worse = PacketScore(
        packet="p", split="development", expected_status="draft", status="scored",
        field_correct=1, field_total=2,
    )  # fmt: skip
    assert regressions([worse], {"p": "0.900"}) == ["p: field accuracy 0.500 < baseline 0.900"]
    assert regressions([worse], {"p": "0.500"}) == []


async def test_packets_without_recordings_report_not_recorded(tmp_path: Path) -> None:
    packet = tmp_path / "packets" / "tr-valves-road-2024"
    (packet / "files").mkdir(parents=True)
    (packet / "expected.json").write_text(json.dumps(EXPECTED), encoding="utf-8")
    (packet / "files" / "invoice.png").write_bytes(
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    )  # not a readable PNG: becomes a problem, not a crash
    results = await run_corpus(tmp_path, get_settings(), holdout=False, mode=RecordingMode.REPLAY)
    assert [r.status for r in results] == ["scored"]
    assert any("invoice.png" in p for p in results[0].problems)


def test_document_types_are_scored_per_expected_document() -> None:
    run = [
        RunDocument(filename="invoice.pdf", pages=(1, 2), doc_type="commercial_invoice"),
        RunDocument(filename="invoice.pdf", pages=(3, 3), doc_type="other"),
        RunDocument(filename="cmr.pdf", pages=(1, 1), doc_type="cmr"),
    ]
    result = score(ExpectedPacket.model_validate(EXPECTED), state(), run)
    assert (result.document_correct, result.document_total) == (2, 3)
    assert "document invoice.pdf p3: expected packing_list, got other" in result.misses


def test_xml_problems_name_the_packet_gaps_but_not_the_company_details() -> None:
    empty = project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"),),
            observations=(obs("inv", "header.invoice_currency", "EUR"),),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    problems = xml_problems(empty)
    assert "GOODITEM missing: packet" in problems
    assert not any("export." in p for p in problems)  # the test company fills MISV details
