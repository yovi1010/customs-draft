"""Excel and PDF exports: the five tables, in bg or en, numbers kept as numbers."""

import io
from datetime import date
from decimal import Decimal

import pypdfium2 as pdfium
from builders import doc, obs
from openpyxl import load_workbook

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.preparation import DocumentReading, ModelUse, preparation
from docuai.export.excel import write_excel
from docuai.export.pdf import write_pdf
from docuai.export.summary import summarize
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")


def state() -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV,),
            observations=(
                obs("inv", "header.invoice_currency", "EUR"),
                obs("inv", "header.invoice_total", "2.000,00"),
                obs("inv", "row.description", "Ball valve", row_number=1),
                obs("inv", "row.amount", "2.000,00", row_number=1),
            ),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_excel_has_one_sheet_per_table_with_numbers_as_numbers() -> None:
    workbook = load_workbook(io.BytesIO(write_excel(summarize(state(), "bg"))))
    assert workbook.sheetnames == [
        "Декларация",
        "Стокови редове",
        "Митническа стойност",
        "Документи",
        "Отворени констатации",
    ]
    lines = workbook["Стокови редове"]
    amount_column = [c.value for c in lines[1]].index("Стойност") + 1
    assert Decimal(str(lines.cell(row=2, column=amount_column).value)) == Decimal("2000.00")
    value = workbook["Митническа стойност"]
    columns = [c.value for c in value[1]]
    customs = value.cell(row=2, column=columns.index("Митническа стойност (EUR)") + 1).value
    assert Decimal(str(customs)) == Decimal("2000.00")
    findings = workbook["Отворени констатации"]
    assert findings.max_row > 1  # e.g. DOC-01: no transport document


def test_pdf_opens_with_the_draft_notice_and_findings() -> None:
    pdf = pdfium.PdfDocument(write_pdf(summarize(state(), "en"), "en"))
    first = pdf[0].get_textpage().get_text_range()
    assert "Import declaration draft" in first
    assert "Not a filing" in first
    assert "No transport document" in first
    assert len(pdf) == 5  # cover with findings, header, lines, value, documents


def test_pdf_page_one_shows_how_the_draft_was_prepared() -> None:
    projected = state()
    prepared = preparation(
        projected,
        (DocumentReading(document_id="inv", first_page=1, last_page=2, text_sources=("ocr",)),),
        taric_date=date(2026, 10, 1),
        extractor_versions=("invoice:abc123",),
        models=(ModelUse(stage="extract", provider="anthropic", model="claude-test"),),
    )
    pdf = pdfium.PdfDocument(write_pdf(summarize(projected, "en", prepared), "en"))
    first = pdf[0].get_textpage().get_text_range()
    expected = (
        "How this draft was prepared", "Invoice p1", "· OCR", "2026-10-01", "invoice:abc123",
        "anthropic · claude-test", "No transport document",
    )  # fmt: skip
    for text in expected:
        assert text in first


def test_bulgarian_pdf_keeps_cyrillic() -> None:
    pdf = pdfium.PdfDocument(write_pdf(summarize(state(), "bg"), "bg"))
    assert "Чернова на вносна декларация" in pdf[0].get_textpage().get_text_range()
