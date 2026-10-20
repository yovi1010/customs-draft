"""How this draft was prepared (ARCHITECTURE.md §5.6): the summary atop the attention pane.

Pure: the caller loads what the database holds about reading the packet (pages per
document, how each page was read, extractor versions, models called); this module adds
what the projected state says (field counts, open findings, the exchange rate used).
The same summary is page 1 of the PDF export.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from docuai.draft.findings import Severity
from docuai.draft.model import ChosenBy, DraftField, DraftState, FieldStatus

type ReadBy = Literal["text_layer", "ocr", "mixed"]
type TextSource = Literal["native", "ocr"]


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DocumentReading(_Frozen):
    """What ingest stored about one document: its pages and how each page was read."""

    document_id: str
    first_page: int
    last_page: int
    text_sources: tuple[TextSource, ...] = ()  # one per page read; empty while processing


class ModelUse(_Frozen):
    stage: str  # segment, extract, hs_suggest
    provider: str
    model: str


class PreparedDocument(_Frozen):
    document_id: str
    doc_type: str  # after the user's type fixes
    first_page: int
    last_page: int
    read_by: ReadBy | None  # None while the pages are not read yet
    excluded: bool


class FieldCounts(_Frozen):
    from_documents: int
    derived: int  # computed by a rule or a declaration default
    suggested: int
    edited: int
    missing: int


class RateUsed(_Frozen):
    currency: str
    published_on: str | None
    source: str


class Preparation(_Frozen):
    documents: tuple[PreparedDocument, ...]
    fields: FieldCounts
    open_decisions: int
    open_checks: int
    taric_date: date
    rate: RateUsed | None  # None when the invoice is in the national currency or has no rate
    extractor_versions: tuple[str, ...]
    models: tuple[ModelUse, ...]


def preparation(
    state: DraftState,
    readings: Sequence[DocumentReading],
    *,
    taric_date: date,
    extractor_versions: Iterable[str],
    models: Iterable[ModelUse],
) -> Preparation:
    by_id = {reading.document_id: reading for reading in readings}
    documents = tuple(
        PreparedDocument(
            document_id=document.document_id,
            doc_type=document.doc_type,
            first_page=reading.first_page,
            last_page=reading.last_page,
            read_by=_read_by(reading.text_sources),
            excluded=not document.usable,
        )
        for document in state.documents
        if (reading := by_id.get(document.document_id)) is not None
    )
    open_findings = [f for f in state.findings if not f.accepted]
    valuation = state.draft.valuation
    rate = valuation.rate if valuation is not None else None
    return Preparation(
        documents=documents,
        fields=_counts(state),
        open_decisions=sum(1 for f in open_findings if f.severity is Severity.DECISION),
        open_checks=sum(1 for f in open_findings if f.severity is Severity.CHECK),
        taric_date=taric_date,
        rate=(
            RateUsed(currency=rate.currency, published_on=rate.published_on, source=rate.source)
            if rate is not None and rate.source
            else None
        ),
        extractor_versions=tuple(sorted(set(extractor_versions))),
        models=tuple(sorted(set(models), key=lambda m: (m.stage, m.provider, m.model))),
    )


def _read_by(sources: Sequence[TextSource]) -> ReadBy | None:
    kinds = set(sources)
    if not kinds:
        return None
    if kinds == {"native"}:
        return "text_layer"
    return "ocr" if kinds == {"ocr"} else "mixed"


def _counts(state: DraftState) -> FieldCounts:
    fields: list[DraftField] = list(state.draft.header.values())
    for line in state.draft.lines:
        fields.extend(line.fields.values())
    kinds = [_kind(field) for field in fields]
    return FieldCounts(
        from_documents=kinds.count("documents"),
        derived=kinds.count("derived"),
        suggested=kinds.count("suggested"),
        edited=kinds.count("edited"),
        missing=kinds.count("missing"),
    )


def _kind(field: DraftField) -> str:
    if field.status is FieldStatus.MISSING or field.value is None:
        return "missing"
    chosen = field.decision.chosen_by
    if chosen is ChosenBy.USER_COMMAND or field.status is FieldStatus.EDITED:
        return "edited"
    if chosen in (ChosenBy.SUGGESTION, ChosenBy.MEMORY):
        return "suggested"
    if chosen in (ChosenBy.DERIVED, ChosenBy.DEFAULT):
        return "derived"
    return "documents"
