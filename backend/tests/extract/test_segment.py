import json
from decimal import Decimal
from pathlib import Path

import pytest
from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.document_types import load_document_types
from docuai.draft.precedence import load_precedence
from docuai.extract.segment import segment_file, system_prompt
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

REPO = Path(__file__).resolve().parents[3]


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, answer: object) -> None:
        self.answer = answer
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(text=json.dumps(self.answer), usage=Usage())


def three_page_pdf() -> bytes:
    headings = ("COMMERCIAL INVOICE No 7", "Terms and conditions of sale", "PACKING LIST")
    return text_pdf(*([f"{h} line {i}" for i in range(12)] for h in headings), step=20, size=10)


async def run(tmp_path: Path, answer: object) -> tuple[object, Scripted]:
    ingested = await ingest_file(three_page_pdf(), "merged.pdf", LocalDiskStorage(tmp_path / "f"))
    provider = Scripted(answer)
    client = LlmClient(provider, FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    return await segment_file(ingested, client, model="cheap"), provider


def doc(first: int, last: int, doc_type: str, certainty: str = "high") -> dict[str, object]:
    return {"first_page": first, "last_page": last, "doc_type": doc_type, "certainty": certainty}


async def test_merged_pdf_is_split_into_typed_documents(tmp_path: Path) -> None:
    answer = {"documents": [doc(1, 2, "commercial_invoice"), doc(3, 3, "packing_list", "low")]}
    result, provider = await run(tmp_path, answer)
    invoice, packing = result.segments  # type: ignore[attr-defined]
    assert invoice.document.document_id.endswith(":1-2")
    assert [p.number for p in invoice.document.pages] == [1, 2]
    assert (packing.document.doc_type, packing.type_confidence) == ("packing_list", Decimal("0.60"))
    assert result.problems == ()  # type: ignore[attr-defined]
    assert "[page 3]\nPACKING LIST line 0" in provider.requests[0].user[0].text  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (
            {"documents": [doc(1, 1, "commercial_invoice"), doc(3, 3, "packing_list")]},
            "expected to start at 2",
        ),
        ({"documents": [doc(1, 3, "invoice_like_thing")]}, "unknown document type"),
    ],
)
async def test_bad_answers_become_one_other_document(
    tmp_path: Path, answer: object, problem: str
) -> None:
    result, _ = await run(tmp_path, answer)
    (only,) = result.segments  # type: ignore[attr-defined]
    assert only.document.doc_type == "other"
    assert len(only.document.pages) == 3
    assert any(problem in p for p in result.problems)  # type: ignore[attr-defined]


def test_registry_lists_every_type_in_the_prompt() -> None:
    prompt = system_prompt(load_document_types())
    assert "{document_types}" not in prompt
    assert "- `atr`: A.TR movement certificate" in prompt


def test_precedence_only_names_registered_types() -> None:
    types = load_document_types()
    table = load_precedence()
    named = {*table.line_drivers, *table.default_order}
    for group in table.groups.values():
        named.update(group.order)
    assert sorted(t for t in named if not types.known(t)) == []


@pytest.mark.parametrize("language", ["en", "bg"])
def test_every_document_type_has_a_ui_label(language: str) -> None:
    catalogue = json.loads(
        (REPO / "frontend" / "src" / "i18n" / f"{language}.json").read_text("utf-8")
    )
    missing = [t for t in load_document_types().types if f"document.type.{t}" not in catalogue]
    assert missing == []


@pytest.mark.parametrize("language", ["en", "bg"])
def test_every_draft_field_has_a_ui_label(language: str) -> None:
    from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS

    catalogue = json.loads(
        (REPO / "frontend" / "src" / "i18n" / f"{language}.json").read_text("utf-8")
    )
    keys = [f"field.header.{f.name}" for f in HEADER_FIELDS] + [
        f"field.line.{f.name}" for f in LINE_FIELDS
    ]
    assert [key for key in keys if key not in catalogue] == []


async def test_a_split_that_stops_early_gives_the_last_pages_to_the_last_document(
    tmp_path: Path,
) -> None:
    answer = {"documents": [doc(1, 1, "commercial_invoice"), doc(2, 2, "packing_list")]}
    result, _ = await run(tmp_path, answer)
    types = [(s.document.doc_type, len(s.document.pages)) for s in result.segments]  # type: ignore[attr-defined]
    assert types == [("commercial_invoice", 1), ("packing_list", 2)]
    assert any("added to the last document" in p for p in result.problems)  # type: ignore[attr-defined]
