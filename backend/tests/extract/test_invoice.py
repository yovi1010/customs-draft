"""Invoice extraction in-process: PDF -> ingest -> extract (scripted model) -> project()."""

import json
from decimal import Decimal
from pathlib import Path

import pymupdf

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.extract.evidence import DocumentPages
from docuai.extract.invoice import extract_invoice, extractor_version
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, TextPart, Usage
from docuai.projection.project import ProjectionInputs, project

LINES = [
    "COMMERCIAL INVOICE No 2024-118",  # p1L1
    "Delivery terms FCA Izmir",  # p1L2
    "Country of origin TR",  # p1L3
    "Ball valve DN50 240 PCS 18.240,00 EUR",  # p1L4
    "Gate valve DN80 120 PCS 30.080,00 EUR",  # p1L5
    "Total gross weight 1,226 t",  # p1L6
    "Total 48.320,00 EUR",  # p1L7
]


def row(line: str, description: str, quantity: str, amount: str) -> dict[str, object]:
    return {
        "lines": [line], "description": {"value": description, "line": line},
        "article_no": None, "quantity": {"value": quantity, "unit": "PCS", "line": line},
        "amount": {"value": amount, "currency": "EUR", "line": line}, "net_mass": None,
        "gross_mass": None,
        "commodity_code": None, "origin": None, "packages_count": None,
    }  # fmt: skip


ANSWER = {
    "decimal_separator": ",",
    "header": {
        "invoice_number": {"value": "2024-118", "line": "p1L1"},
        "invoice_date": None,
        "currency": {"value": "EUR", "line": "p1L7"},
        "total_amount": {"value": "48.320,00", "currency": "EUR", "line": "p1L7"},
        "incoterm": {"value": "FCA", "line": "p1L2"},
        "incoterm_place": {"value": "Izmir", "line": "p1L3"},  # wrong line: unverified
        "gross_mass": {"value": "1,226", "unit": "t", "line": "p1L6"},
        "net_mass": None,
        "packages_count": {"value": "10", "line": "p9L1"},  # invented line: dropped
        "packages_kind": None,
        "country_of_origin": {"value": "TR", "line": "p1L3"},
        "seller_name": None,
        "buyer_name": None,
    },
    "rows": [
        row("p1L4", "Ball valve DN50", "240", "18.240,00"),
        row("p1L5", "Gate valve DN80", "120", "30.080,00"),
    ],
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage())


def invoice_pdf() -> bytes:
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    for index, line in enumerate(LINES):
        page.insert_text((72, 100 + 24 * index), line, fontsize=11)
    return bytes(document.tobytes())


async def test_invoice_pdf_to_draft(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    provider = Scripted()
    client = LlmClient(provider, FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")

    part = provider.requests[0].user[0]
    assert isinstance(part, TextPart)
    assert part.text.startswith("BEGIN_DOCUMENT\n--- page 1 ---\n[p1L1] COMMERCIAL INVOICE")
    assert result.problems == ("header.packages_count: cited line p9L1 does not exist",)
    assert result.extractor_version == extractor_version("test-model")[0]
    keys = sorted(o.field_key for o in result.observations)
    assert keys.count("row.origin") == 2  # header origin applied to both rows, with lineage
    assert all(o.derivation is not None for o in result.observations if o.field_key == "row.origin")

    state = project(
        ProjectionInputs(
            documents=(
                DocumentInfo(
                    document_id=document.document_id,
                    doc_type="commercial_invoice",
                    decimal_separator=result.decimal_separator,
                ),
            ),
            observations=result.observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    header = state.draft.header
    assert header["invoice_total"].value == Decimal("48320.00")
    assert header["invoice_currency"].value == "EUR"
    assert header["incoterm"].value == "FCA"
    assert header["gross_mass_kg"].value == Decimal(1226)  # 1,226 t converted by code
    assert header["incoterm_place"].status is FieldStatus.CHECK  # citation did not verify
    assert header["packages_count"].status is FieldStatus.MISSING
    first, second = state.draft.lines
    assert first.fields["description"].value == "Ball valve DN50"
    assert (first.fields["quantity"].value, first.fields["unit"].value) == (Decimal(240), "PCE")
    assert second.fields["amount"].value == Decimal("30080.00")
    assert first.fields["origin"].value == "TR"
    assert not [f for f in state.findings if f.rule_id == "VAL-01"]  # 18240 + 30080 = 48320


async def test_same_document_gives_same_observations_and_row_ids(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    live = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    replay = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.REPLAY)
    first = await extract_invoice(document, live, model="test-model")
    second = await extract_invoice(document, replay, model="test-model")
    assert [o.observation_id for o in first.observations] == [
        o.observation_id for o in second.observations
    ]
