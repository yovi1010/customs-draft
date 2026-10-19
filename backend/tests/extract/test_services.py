"""Service-invoice extraction in-process (scripted model): lines as printed, kind and country
as the model's reading next to the printed text."""

import json
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.evidence import DocumentPages
from docuai.extract.services import extract_services
from docuai.facts.observations import Observation
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

LINES = [
    "Invoice No 5000011387 Date 20.05.2020",  # p1L1
    "Port of discharge VARNA WEST TERMINAL",  # p1L2
    "TERMINAL HANDLING CHARGE POD 381,39 BGN",  # p1L3
    "DESTINATION TRUCKING VARNA - DEVNYA 234,70 BGN",  # p1L4
    "Total 616,09 BGN VAT 0",  # p1L5
]


def line(description: str, kind: str, amount: str, at: str, **places: object) -> object:
    return {
        "lines": [at],
        "description": {"value": description, "line": at},
        "kind": kind,
        "amount": {"value": amount, "currency": "BGN", "line": at},
        "from_place": places.get("from_place"),
        "to_place": places.get("to_place"),
        "from_country": places.get("from_country", ""),
        "to_country": places.get("to_country", ""),
    }


ANSWER = {
    "decimal_separator": ",",
    "document_number": {"value": "5000011387", "line": "p1L1"},
    "document_date": {"value": "20.05.2020", "line": "p1L1"},
    "issuer": None,
    "total_amount": {"value": "616,09", "currency": "BGN", "line": "p1L5"},
    "vat_rate": {"value": "0", "line": "p1L5"},
    "services": [
        line("TERMINAL HANDLING CHARGE POD", "handling", "381,39", "p1L3",
             to_place={"value": "VARNA WEST TERMINAL", "line": "p1L2"}, to_country="bg"),
        line("DESTINATION TRUCKING", "transport", "234,70", "p1L4",
             from_place={"value": "VARNA", "line": "p1L4"}, from_country="BG",
             to_place={"value": "DEVNYA", "line": "p1L4"}, to_country="XX"),
    ],
}  # fmt: skip


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage())


async def extract(tmp_path: Path) -> tuple[Observation, ...]:
    ingested = await ingest_file(text_pdf(LINES), "fwd.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="freight_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_services(document, client, model="test-model")
    assert result.problems == ()
    assert result.extractor_version.startswith("extract_services.v1:")
    return result.observations


async def test_each_service_line_is_a_row_with_its_kind_and_places(tmp_path: Path) -> None:
    found = await extract(tmp_path)
    rows = {o.row_id for o in found if o.field_key.startswith("service.")}
    assert len(rows) == 2
    described = [
        (o.raw_value, o.normalized_value) for o in found if o.field_key == "service.description"
    ]
    assert described == [
        ("TERMINAL HANDLING CHARGE POD", "handling"),
        ("DESTINATION TRUCKING", "transport"),
    ]
    places = [
        (o.field_key, o.raw_value, o.normalized_value) for o in found if "place" in o.field_key
    ]
    assert places == [
        ("service.to_place", "VARNA WEST TERMINAL", "BG"),  # the model's country, upper-cased
        ("service.from_place", "VARNA", "BG"),
        ("service.to_place", "DEVNYA", None),  # not a country code: no reading
    ]  # fmt: skip


async def test_document_fields_and_vat_rate(tmp_path: Path) -> None:
    found = {o.field_key: o.raw_value for o in await extract(tmp_path)}
    assert found["document.number"] == "5000011387"
    assert found["document.amount"] == "616,09"
    assert found["document.currency"] == "BGN"
    assert found["document.vat_rate"] == "0"
