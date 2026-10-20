"""Tier-2 key-fields extraction in-process (scripted model)."""

import json
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.evidence import DocumentPages
from docuai.extract.key_fields import extract_key_fields
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

LINES = [
    "CERTIFICATE OF ORIGIN No A 1916808",  # p1L1
    "Issued by Istanbul Chamber of Commerce 11.03.2024",  # p1L2
    "Country of Origin Belgium",  # p1L3
    "Invoice CI-TR-24-127-2",  # p1L4
    "PVC INOVYN 267RC 22840 KGS",  # p1L5
    "HS CODE 3904 10 00",  # p1L6
]


def answer(goods: list[object]) -> dict[str, object]:
    return {
        "decimal_separator": None,
        "document_number": {"value": "A 1916808", "line": "p1L1"},
        "document_date": {"value": "11.03.2024", "line": "p1L2"},
        "issuer": {"value": "Istanbul Chamber of Commerce", "line": "p1L2"},
        "origin": {"value": "Belgium", "line": "p1L3"},
        "invoices": [{"value": "CI-TR-24-127-2", "line": "p1L4"}],
        "amount": None,
        "gross_mass": {"value": "22840", "unit": "KGS", "line": "p1L5", "unit_line": "p1L5"},
        "packages_count": None,
        "goods": goods,
    }


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    def __init__(self, reply: dict[str, object]) -> None:
        self.reply = reply

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        return LlmCompletion(text=json.dumps(self.reply), usage=Usage())


async def extract(tmp_path: Path, reply: dict[str, object]) -> dict[str, list[str]]:
    ingested = await ingest_file(text_pdf(LINES), "coo.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="certificate_of_origin",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(Scripted(reply), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_key_fields(document, client, model="test-model")
    assert result.problems == ()
    found: dict[str, list[str]] = {}
    for o in result.observations:
        found.setdefault(o.field_key, []).append(o.normalized_value or o.raw_value)
    return found


async def test_key_fields_and_a_document_wide_origin(tmp_path: Path) -> None:
    found = await extract(tmp_path, answer([]))
    assert found["document.number"] == ["A 1916808"]
    assert found["document.invoice_ref"] == ["CI-TR-24-127-2"]
    assert found["document.origin"] == ["Belgium"]
    assert found["header.gross_mass_kg"] == ["22840"]
    assert "row.origin" not in found


async def test_listed_goods_with_their_own_origin_take_the_document_origin_per_row(
    tmp_path: Path,
) -> None:
    goods = [
        {"lines": ["p1L5"], "description": {"value": "PVC INOVYN 267RC", "line": "p1L5"},
         "origin": None, "commodity_code": None},
        {"lines": ["p1L5"], "description": {"value": "PVC INOVYN 267RC", "line": "p1L5"},
         "origin": {"value": "Belgium", "line": "p1L3"}, "commodity_code": None},
    ]  # fmt: skip
    found = await extract(tmp_path, answer(goods))
    assert found["row.origin"] == ["Belgium", "Belgium"]  # one printed, one by lineage
    assert "document.origin" not in found


async def test_goods_listed_for_their_code_keep_the_document_wide_origin(
    tmp_path: Path,
) -> None:
    code = {"value": "3904 10 00", "line": "p1L6"}
    goods = [{"lines": ["p1L5"], "description": {"value": "PVC INOVYN 267RC", "line": "p1L5"},
              "origin": None, "commodity_code": code}]  # fmt: skip
    found = await extract(tmp_path, answer(goods))
    assert found["document.origin"] == ["Belgium"]
    assert found["row.commodity_code"] == ["3904 10 00"]
    assert "row.origin" not in found
