"""PDF export (ARCHITECTURE.md §5.3): the draft on paper, with the findings cover sheet.

Page 1 says what it is (a draft, not a filing), how it was prepared (ARCHITECTURE.md §5.6)
and lists every open finding; the header, goods lines and documents follow. Cyrillic needs a
TrueType font: DejaVu Sans or Arial when installed, else Helvetica (Latin only).
"""

import io
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from babel.numbers import format_decimal
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from docuai.export.summary import Cell, ExportSummary, Locale
from docuai.export.summary import Table as SummaryTable

FONTS = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
)


@lru_cache(maxsize=1)
def _font() -> str:
    for path in FONTS:
        if path.is_file():
            pdfmetrics.registerFont(TTFont("ExportBody", str(path)))
            return "ExportBody"
    return "Helvetica"


def write_pdf(summary: ExportSummary, locale: Locale) -> bytes:
    font = _font()
    body = ParagraphStyle("body", fontName=font, fontSize=8, leading=10)
    heading = ParagraphStyle("heading", fontName=font, fontSize=13, leading=17, spaceAfter=4)
    title = ParagraphStyle("title", fontName=font, fontSize=16, leading=20, spaceAfter=6)
    *tables, findings = summary.tables
    story = [Paragraph(summary.title, title), Paragraph(summary.note, body), Spacer(1, 6 * mm)]
    if summary.preparation is not None:
        prepared = summary.preparation
        story += [Paragraph(prepared.title, heading), _table(prepared, body, locale)]
        story += [Spacer(1, 6 * mm)]
    story += [Paragraph(findings.title, heading)]
    story += (
        [_table(findings, body, locale)]
        if findings.rows
        else [Paragraph(summary.no_findings, body)]
    )
    for table in tables:
        story += [PageBreak(), Paragraph(table.title, heading), _table(table, body, locale)]
    out = io.BytesIO()
    document = SimpleDocTemplate(
        out, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm, title=summary.title,
    )  # fmt: skip
    document.build(story)
    return out.getvalue()


def _table(table: SummaryTable, style: ParagraphStyle, locale: Locale) -> Table:
    data = [[Paragraph(column, style) for column in table.columns]]
    data += [[Paragraph(_text(cell, locale), style) for cell in row] for row in table.rows]
    result = Table(data, repeatRows=1)
    result.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return result


def _text(cell: Cell, locale: Locale) -> str:
    if cell is None:
        return ""
    if isinstance(cell, Decimal):
        return format_decimal(cell, locale=locale, decimal_quantization=False)
    return cell.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
