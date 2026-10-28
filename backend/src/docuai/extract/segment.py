"""Segmentation: split one ingested file into typed documents (ARCHITECTURE.md §8, stage `segment`).

Page-stream segmentation in two steps (docs/decisions/segmentation-2026-10.md):
1. The model perceives every page on its own: its type, whether it starts with a heading,
   its printed page number, its own reference numbers, its issuer, continuation cues.
   Long files go in windows of pages, so each page is seen with its head and its foot.
2. Code groups the pages into contiguous documents from those cues (`boundaries.py`).

An answer that fails the check (a page missing or repeated, a type outside the registry)
is not repaired: the whole file becomes one `other` document and the problem is reported,
so the packet still gets a draft (a blocker is raised later only if no invoice-like
document exists).
"""

import asyncio
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.draft.document_types import DocumentTypes, load_document_types
from docuai.extract.boundaries import group_pages
from docuai.extract.evidence import DocumentPages
from docuai.extract.schemas.segment import PagePerception, SegmentationAnswer
from docuai.facts.layout import IngestedFile, Page
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt

PROMPT = "segment_pages.v1"
PARAMS = GenerationParams(max_output_tokens=8000)
HEAD_LINES = 45  # titles printed below a long letterhead or a bilingual form header
FOOT_LINES = 10  # page numbers, "carried forward" and totals sit at the foot
PAGES_PER_CALL = 6  # a window of pages per call: each page keeps its head and foot
CERTAINTY = {True: Decimal("0.90"), False: Decimal("0.60")}


class Segment(BaseModel):
    model_config = ConfigDict(frozen=True)

    document: DocumentPages
    type_confidence: Decimal


class SegmentationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    segments: tuple[Segment, ...]
    traces: tuple[CallTrace, ...]
    problems: tuple[str, ...]


def page_preview(page: Page) -> str:
    texts = [line.text for line in page.lines]
    if not texts:
        return "(no text)"
    if len(texts) <= HEAD_LINES + FOOT_LINES:
        return "\n".join(texts)
    skipped = len(texts) - HEAD_LINES - FOOT_LINES
    return "\n".join([*texts[:HEAD_LINES], f"(... {skipped} lines ...)", *texts[-FOOT_LINES:]])


def windows(pages: tuple[Page, ...]) -> list[tuple[Page, ...]]:
    return [pages[i : i + PAGES_PER_CALL] for i in range(0, len(pages), PAGES_PER_CALL)]


def window_text(window: tuple[Page, ...], page_count: int) -> str:
    body = "\n".join(f"[page {page.number}]\n{page_preview(page)}" for page in window)
    where = f"pages {window[0].number}-{window[-1].number} of a file of {page_count} pages"
    return f"BEGIN_FILE ({where})\n{body}\nEND_FILE"


def system_prompt(types: DocumentTypes) -> str:
    listing = "\n".join(f"- `{name}`: {t.description}" for name, t in types.types.items())
    return load_prompt(PROMPT).text.replace("{document_types}", listing)


async def segment_file(ingested: IngestedFile, client: LlmClient, model: str) -> SegmentationResult:
    types = load_document_types()
    system = system_prompt(types)
    page_count = len(ingested.pages)
    calls = await asyncio.gather(
        *(
            client.structured(
                model=model,
                system=system,
                user=(TextPart(text=window_text(window, page_count)),),
                response_model=SegmentationAnswer,
                params=PARAMS,
            )
            for window in windows(ingested.pages)
        )
    )
    traces = tuple(trace for _, trace in calls)
    perceptions = [page for answer, _ in calls for page in answer.pages]
    problems = check_pages(perceptions, ingested, types)
    if problems:
        whole = _segment(ingested, 1, page_count, "other", Decimal("0.30"))
        return SegmentationResult(segments=(whole,), traces=traces, problems=tuple(problems))
    ordered = sorted(perceptions, key=lambda p: p.page)
    segments = tuple(
        _segment(ingested, d.first_page, d.last_page, d.doc_type, CERTAINTY[d.certain])
        for d in group_pages(ordered)
    )
    return SegmentationResult(segments=segments, traces=traces, problems=())


def check_pages(
    perceptions: list[PagePerception], ingested: IngestedFile, types: DocumentTypes
) -> list[str]:
    problems: list[str] = []
    wanted = [page.number for page in ingested.pages]
    got = sorted(p.page for p in perceptions)
    if got != wanted:
        problems.append(f"answer describes pages {got}, the file has pages {wanted}")
    for perception in perceptions:
        if not types.known(perception.doc_type):
            name = perception.doc_type
            problems.append(f"page {perception.page}: unknown document type {name!r}")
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
