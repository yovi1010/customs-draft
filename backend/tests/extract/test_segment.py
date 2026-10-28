import json
from decimal import Decimal
from pathlib import Path

import pytest
from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.document_types import load_document_types
from docuai.draft.precedence import load_precedence
from docuai.extract.segment import SegmentationResult, segment_file, system_prompt
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

REPO = Path(__file__).resolve().parents[3]


class Scripted:
    """Answers each window call with the perceptions of the pages it was shown."""

    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, perceptions: dict[int, dict[str, object]]) -> None:
        self.perceptions = perceptions
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        text = request.user[0].text  # type: ignore[union-attr]
        shown = [n for n in self.perceptions if f"[page {n}]{chr(10)}" in text]
        answer = {"pages": [self.perceptions[n] for n in shown]}
        return LlmCompletion(text=json.dumps(answer), usage=Usage())


def pdf(*headings: str, lines: int = 12) -> bytes:
    return text_pdf(*([f"{h} line {i}" for i in range(lines)] for h in headings), step=10, size=6)


async def run(
    tmp_path: Path, perceptions: dict[int, dict[str, object]], data: bytes | None = None
) -> tuple[SegmentationResult, Scripted]:
    headings = ("COMMERCIAL INVOICE No 7", "Terms and conditions of sale", "PACKING LIST")
    ingested = await ingest_file(data or pdf(*headings), "merged.pdf", LocalDiskStorage(tmp_path))
    provider = Scripted(perceptions)
    client = LlmClient(provider, FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    return await segment_file(ingested, client, model="cheap"), provider


def page(number: int, doc_type: str, *, heading: bool = True, **cues: object) -> dict[str, object]:
    return {
        "page": number, "doc_type": doc_type, "certainty": cues.pop("certainty", "high"),
        "heading": heading, "page_number": None, "page_total": None,
        "references": [], "issuer": None, "continued": False,
    } | cues  # fmt: skip


async def test_merged_pdf_is_split_into_typed_documents(tmp_path: Path) -> None:
    answer = {
        1: page(1, "commercial_invoice", references=["7"]),
        2: page(2, "other", heading=False, certainty="low"),
        3: page(3, "packing_list", certainty="low"),
    }
    result, provider = await run(tmp_path, answer)
    invoice, packing = result.segments
    assert invoice.document.document_id.endswith(":1-2")
    assert invoice.document.doc_type == "commercial_invoice"
    assert invoice.type_confidence == Decimal("0.90")
    assert (packing.document.doc_type, packing.type_confidence) == ("packing_list", Decimal("0.60"))
    assert result.problems == ()
    assert "[page 3]" + chr(10) + "PACKING LIST line 0" in provider.requests[0].user[0].text  # type: ignore[union-attr]


async def test_long_files_go_in_windows_and_long_pages_keep_their_foot(tmp_path: Path) -> None:
    data = pdf(*(f"PAGE {n}" for n in range(1, 9)), lines=70)
    answer = {n: page(n, "safety_data_sheet", heading=n == 1) for n in range(1, 9)}
    result, provider = await run(tmp_path, answer, data)
    assert [len(s.document.pages) for s in result.segments] == [8]
    first, second = (r.user[0].text for r in provider.requests)  # type: ignore[union-attr]
    assert "pages 1-6 of a file of 8 pages" in first
    assert "[page 7]" in second
    assert "[page 6]" not in second
    assert "PAGE 1 line 69" in first
    assert "PAGE 1 line 50" not in first
    assert len(result.traces) == 2


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ({1: page(1, "commercial_invoice"), 3: page(3, "packing_list")}, "the file has pages"),
        (
            {1: page(1, "invoice_like_thing"), 2: page(2, "other"), 3: page(3, "other")},
            "unknown document type",
        ),
    ],
)
async def test_bad_answers_become_one_other_document(
    tmp_path: Path, answer: dict[int, dict[str, object]], problem: str
) -> None:
    result, _ = await run(tmp_path, answer)
    (only,) = result.segments
    assert only.document.doc_type == "other"
    assert len(only.document.pages) == 3
    assert any(problem in p for p in result.problems)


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
