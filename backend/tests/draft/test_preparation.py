"""The Preparation summary (ARCHITECTURE.md §5.6): documents, field counts, open items."""

from datetime import date

from builders import doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.preparation import DocumentReading, ModelUse, preparation
from docuai.projection.project import ProjectionInputs, project


def state() -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"), doc("pl", "packing_list")),
            observations=(
                obs("inv", "header.invoice_currency", "EUR"),
                obs("inv", "header.invoice_total", "2.000,00"),
                obs("inv", "row.description", "Ball valve", row_number=1),
                obs("inv", "row.amount", "2.000,00", row_number=1),
            ),
            commands=(set_value("c1", f"lines[{row('inv', 1)}].origin", "TR", None),),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_documents_say_how_each_was_read() -> None:
    prepared = preparation(
        state(),
        (
            DocumentReading(
                document_id="inv", first_page=1, last_page=2, text_sources=("native", "native")
            ),
            DocumentReading(document_id="pl", first_page=3, last_page=3, text_sources=("ocr",)),
        ),
        taric_date=date(2026, 10, 1),
        extractor_versions=("invoice:abc", "invoice:abc"),
        models=(ModelUse(stage="extract", provider="anthropic", model="m"),) * 2,
    )
    assert [(d.doc_type, d.read_by) for d in prepared.documents] == [
        ("commercial_invoice", "text_layer"),
        ("packing_list", "ocr"),
    ]
    assert prepared.extractor_versions == ("invoice:abc",)
    assert len(prepared.models) == 1
    assert prepared.rate is None  # EUR needs no rate


def test_field_counts_cover_every_field_once() -> None:
    projected = state()
    counts = preparation(
        projected, (), taric_date=date(2026, 10, 1), extractor_versions=(), models=()
    ).fields
    total = len(projected.draft.header) + sum(len(line.fields) for line in projected.draft.lines)
    assert counts.from_documents >= 3
    assert counts.edited == 1
    assert sum(counts.model_dump().values()) == total
