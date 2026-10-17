"""Packing-list extraction in-process: PDF -> ingest -> extract (scripted model)."""

import json
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.evidence import DocumentPages
from docuai.extract.packing_list import extract_packing_list
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

LINES = [
    "PACKING LIST No 2024-118",  # p1L1
    "Article Description Bags Net (KG) Gross (KG)",  # p1L2
    "A-1 Granules white 16 12.800,00 13.008,00",  # p1L3
    "A-2 Granules black 4 3.200,00 3.252,00",  # p1L4
    "TOTAL 20 BIGBAGS Gross weight 16.260,00 KG",  # p1L5
]


def mass(value: str, line: str) -> dict[str, object]:
    return {"value": value, "unit": "KG", "line": line, "unit_line": "p1L2"}


def row(line: str, article: str, description: str, bags: str, net: str, gross: str) -> object:
    return {
        "lines": [line], "description": {"value": description, "line": line},
        "article_no": {"value": article, "line": line}, "quantity": None,
        "net_mass": mass(net, line), "gross_mass": mass(gross, line),
        "packages_count": {"value": bags, "line": line},
    }  # fmt: skip


ANSWER = {
    "decimal_separator": ",",
    "header": {
        "gross_mass": {"value": "16.260,00", "unit": "KG", "line": "p1L5", "unit_line": "p1L5"},
        "net_mass": None,
        "packages_count": {"value": "20", "line": "p1L5"},
        "packages_kind": {"value": "BIGBAGS", "line": "p1L5"},
    },
    "rows": [
        row("p1L3", "A-1", "Granules white", "16", "12.800,00", "13.008,00"),
        row("p1L4", "A-2", "Granules black", "4", "3.200,00", "3.252,00"),
    ],
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage())


async def test_packing_list_totals_and_rows(tmp_path: Path) -> None:
    ingested = await ingest_file(text_pdf(LINES), "pl.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="packing_list",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_packing_list(document, client, model="test-model")
    assert result.problems == ()
    by_key = {(o.field_key, o.raw_value): o for o in result.observations}
    assert by_key[("header.gross_mass_kg", "16.260,00")].normalized_value == "16260"
    assert ("header.packages_kind", "BIGBAGS") in by_key
    gross = [o for o in result.observations if o.field_key == "row.gross_mass_kg"]
    assert [o.normalized_value for o in gross] == ["13008", "3252"]  # unit from the heading
    assert len({o.row_id for o in gross}) == 2
