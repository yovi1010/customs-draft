"""Segmentation: split one ingested file into typed documents (ARCHITECTURE.md §8, stage `segment`).

The model classifies; code checks the answer: page ranges must cover every page once, in
order, and types must be in the registry. An answer that fails the check is not repaired:
the whole file becomes one `other` document and the problem is reported, so the packet
still gets a draft (a blocker is raised later only if no invoice-like document exists).
"""

import itertools
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.draft.document_types import DocumentTypes, load_document_types
from docuai.extract.evidence import DocumentPages
from docuai.extract.schemas.segment import SegmentationAnswer
from docuai.facts.layout import IngestedFile
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt

PROMPT = "segment_file.v1"
PARAMS = GenerationParams(max_output_tokens=16000)
LINES_PER_PAGE = 40  # 12 missed headings printed below the address block
CERTAINTY = {"high": Decimal("0.90"), "low": Decimal("0.60")}


class Segment(BaseModel):
    model_config = ConfigDict(frozen=True)

    document: DocumentPages
    type_confidence: Decimal


class SegmentationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    segments: tuple[Segment, ...]
    trace: CallTrace | None
    problems: tuple[str, ...]


def file_preview(ingested: IngestedFile) -> str:
    parts = []
    for page in ingested.pages:
        head = "\n".join(line.text for line in page.lines[:LINES_PER_PAGE]) or "(no text)"
        parts.append(f"[page {page.number}]\n{head}")
    return "\n".join(parts)


def system_prompt(types: DocumentTypes) -> str:
    listing = "\n".join(f"- `{name}`: {t.description}" for name, t in types.types.items())
    return load_prompt(PROMPT).text.replace("{document_types}", listing)


async def segment_file(ingested: IngestedFile, client: LlmClient, model: str) -> SegmentationResult:
    types = load_document_types()
    answer, trace = await client.structured(
        model=model,
        system=system_prompt(types),
        user=(TextPart(text=f"BEGIN_FILE\n{file_preview(ingested)}\nEND_FILE"),),
        response_model=SegmentationAnswer,
        params=PARAMS,
    )
    answer, notes = complete_trailing_pages(answer, len(ingested.pages))
    problems = check_ranges(answer, len(ingested.pages), types)
    if problems:
        return SegmentationResult(
            segments=(_segment(ingested, 1, len(ingested.pages), "other", Decimal("0.30")),),
            trace=trace,
            problems=tuple(problems),
        )
    return SegmentationResult(
        segments=tuple(
            _segment(ingested, d.first_page, d.last_page, d.doc_type, CERTAINTY[d.certainty])
            for d in answer.documents
        ),
        trace=trace,
        problems=tuple(notes),
    )


def complete_trailing_pages(
    answer: SegmentationAnswer, page_count: int
) -> tuple[SegmentationAnswer, list[str]]:
    """Contiguous documents that stop early (or run past the end) get the last pages.

    A page that continues the previous document belongs to it (prompt rule 3), so pages
    after the last range join the last document instead of discarding the whole split.
    """
    documents = list(answer.documents)
    if not documents or documents[0].first_page != 1:
        return answer, []
    for before, after in itertools.pairwise(documents):
        if after.first_page != before.last_page + 1:
            return answer, []
    last = documents[-1]
    if last.last_page == page_count or last.first_page > page_count:
        return answer, []
    documents[-1] = last.model_copy(update={"last_page": page_count})
    note = f"pages up to {page_count} added to the last document (it ended at {last.last_page})"
    return answer.model_copy(update={"documents": documents}), [note]


def check_ranges(answer: SegmentationAnswer, page_count: int, types: DocumentTypes) -> list[str]:
    problems: list[str] = []
    expected_first = 1
    for document in answer.documents:
        if document.first_page != expected_first or document.last_page < document.first_page:
            problems.append(
                f"pages {document.first_page}-{document.last_page}: expected to start at "
                f"{expected_first} and not end before it starts"
            )
        if not types.known(document.doc_type):
            problems.append(f"unknown document type {document.doc_type!r}")
        expected_first = document.last_page + 1
    if expected_first != page_count + 1:
        problems.append(f"documents cover pages 1-{expected_first - 1} of {page_count}")
    return problems


def _segment(
    ingested: IngestedFile, first: int, last: int, doc_type: str, confidence: Decimal
) -> Segment:
    sha = ingested.file.sha256
    return Segment(
        document=DocumentPages(
            document_id=f"{sha}:{first}-{last}",
            doc_type=doc_type,
            file_id=ingested.file.file_id,
            file_sha256=sha,
            pages=tuple(p for p in ingested.pages if first <= p.number <= last),
        ),
        type_confidence=confidence,
    )
