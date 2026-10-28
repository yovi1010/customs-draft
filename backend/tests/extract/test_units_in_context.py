"""A unit token that means two things ("MTS") is read by the kind of field it is on."""

import json
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.builder import ExtractionResult
from docuai.extract.evidence import DocumentPages
from docuai.extract.invoice import extract_invoice
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

LINES = [
    "COMMERCIAL INVOICE No 2024-118",  # p1L1
    "Delivery terms FCA Izmir",  # p1L2
    "Country of origin TR",  # p1L3
    "HDPE granules 23,375 MTS 18.240,00 EUR",  # p1L4
    "Total gross weight 23,923 MTS",  # p1L5
    "Total 18.240,00 EUR",  # p1L6
]

HEADER: dict[str, object] = {
    "invoice_number": {"value": "2024-118", "line": "p1L1"},
    "invoice_date": None, "currency": {"value": "EUR", "line": "p1L6"},
    "total_amount": {"value": "18.240,00", "currency": "EUR", "line": "p1L6"},
    "incoterm": {"value": "FCA", "line": "p1L2"}, "incoterm_place": None,
    "gross_mass": None, "net_mass": None, "packages_count": None, "packages_kind": None,
    "country_of_origin": {"value": "TR", "line": "p1L3"}, "seller_name": None,
    "buyer_name": None, "origin_statement": None,
}  # fmt: skip


def row(**fields: object) -> dict[str, object]:
    return {
        "lines": ["p1L4"], "description": {"value": "HDPE granules", "line": "p1L4"},
        "article_no": None, "quantity": None,
        "amount": {"value": "18.240,00", "currency": "EUR", "line": "p1L4"},
        "net_mass": None, "gross_mass": None, "commodity_code": None, "origin": None,
        "packages_count": None,
    } | fields  # fmt: skip


def mts(value: str, line: str) -> dict[str, str]:
    return {"value": value, "unit": "MTS", "line": line, "unit_line": line}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, answer: dict[str, object]) -> None:
        self.answer = answer

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        return LlmCompletion(text=json.dumps(self.answer), usage=Usage())


async def _extract(tmp_path: Path, answer: dict[str, object]) -> ExtractionResult:
    ingested = await ingest_file(text_pdf(LINES), "inv.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(Scripted(answer), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    return await extract_invoice(document, client, model="test-model")


async def test_mts_on_a_mass_field_is_metric_tonnes(tmp_path: Path) -> None:
    header = HEADER | {"gross_mass": mts("23,923", "p1L5")}
    granules = row(net_mass=mts("23,375", "p1L4"))
    result = await _extract(tmp_path, _answer(header, granules))
    keys = {o.field_key: o for o in result.observations}
    assert keys["header.gross_mass_kg"].normalized_value == "23923"
    assert keys["row.net_mass_kg"].normalized_value == "23375"
    assert not [k for k in keys if k.endswith(".unit_unread")]  # no MASS-04


async def test_a_quantity_in_mts_is_not_taken_as_a_mass(tmp_path: Path) -> None:
    """On a quantity column "MTS" may be metres of pipe: no net mass is derived from it."""
    result = await _extract(tmp_path, _answer(HEADER, row(quantity=mts("23,375", "p1L4"))))
    assert "row.net_mass_kg" not in {o.field_key for o in result.observations}


def _answer(header: dict[str, object], *rows: dict[str, object]) -> dict[str, object]:
    return {"decimal_separator": ",", "header": header, "rows": list(rows), "adjustments": []}
