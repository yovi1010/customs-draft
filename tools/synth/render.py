"""Render a packet spec's documents as PDFs (reportlab), and "scans" as degraded images.

Each document type is a short list of printed lines drawn top to bottom; layout variety
comes from the language, the number format, merging and scanning, not from code paths.
Turkish and German letters need a TrueType font (Arial on Windows, DejaVu Sans on Linux);
the core Helvetica font covers Latin-1 only. Output is reproducible (no timestamps).
"""

import io
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageFilter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from tools.synth.labels import LABELS
from tools.synth.spec import Document, PacketSpec

A4 = (595.0, 842.0)
FIXED_DATE = time.strptime("2026-01-01", "%Y-%m-%d")  # reproducible scans
FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


def _font() -> str:
    for path in FONT_CANDIDATES:
        if path.is_file():
            pdfmetrics.registerFont(TTFont("Body", str(path)))
            return "Body"
    return "Helvetica"


def number(value: Decimal, decimal: str, places: int = 2) -> str:
    """1234.5 -> '1,234.50' or '1.234,50'."""
    text = f"{value:,.{places}f}"
    return text if decimal == "." else text.replace(",", "_").replace(".", ",").replace("_", ".")


def _invoice(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    n = spec.decimal
    total = doc.overrides.total
    if total is None:
        total = sum((line.amount for line in spec.lines), Decimal(0)) - (spec.credit or 0)
    out = [
        f"{t['invoice']} {t['number']} {spec.invoice_number}",
        f"{t['date']} {spec.invoice_date}",
        f"{t['seller']}: {spec.seller.name}, {spec.seller.address}, {spec.seller.country}",
        f"{t['buyer']}: {spec.buyer.name}, {spec.buyer.address}, {spec.buyer.country}",
        f"{t['terms']}: {spec.incoterm} {spec.incoterm_place}",
        " | ".join(t[k] for k in ("description", "article", "quantity", "unit", "origin"))
        + f" | {t['amount']} {spec.currency}",
    ]
    for line in spec.lines:
        out.append(
            f"{line.description} | {line.article or '-'} | {number(line.quantity, n, 3)} | "
            f"{line.unit} | {line.origin} | {number(line.amount, n)}"
        )
    if spec.credit:
        out.append(f"{t['credit']} {spec.currency} {number(spec.credit, n)}")
    gross = sum((line.gross_kg for line in spec.lines), Decimal(0))
    packages = sum(line.packages for line in spec.lines)
    out += [
        f"{t['total']} {spec.currency} {number(total, n)}",
        f"{t['total_gross']} {number(gross, n)} kg, {packages} {spec.package_kind}",
    ]
    return out


def _packing_list(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    n = spec.decimal
    out = [
        f"{t['packing_list']} {t['number']} {spec.invoice_number}",
        f"{t['description']} | {t['article']} | {t['packages']} | {t['net']} | {t['gross']}",
    ]
    for line in spec.lines:
        out.append(
            f"{line.description} | {line.article or '-'} | {line.packages} {spec.package_kind} | "
            f"{number(line.net_kg, n)} | {number(line.gross_kg, n)}"
        )
    gross = doc.overrides.gross_kg or sum((line.gross_kg for line in spec.lines), Decimal(0))
    packages = doc.overrides.packages or sum(line.packages for line in spec.lines)
    out.append(
        f"{t['total']}: {packages} {spec.package_kind} | {t['total_gross']} {number(gross, n)} kg"
    )
    return out


def _cmr(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    gross = doc.overrides.gross_kg or sum((line.gross_kg for line in spec.lines), Decimal(0))
    packages = doc.overrides.packages or sum(line.packages for line in spec.lines)
    kind = doc.overrides.package_kind or spec.package_kind
    return [
        t["cmr"],
        f"{t['sender']} {spec.seller.name}",
        f"{spec.seller.address}, {spec.seller.country}",
        f"{t['consignee']} {spec.buyer.name}",
        f"{spec.buyer.address}, {spec.buyer.country}",
        f"{t['taking_over']}: {spec.incoterm_place} / {spec.seller.country} {spec.invoice_date}",
        f"{t['pkg_count']}: {packages}   {t['packing']}: {kind}",
        f"{t['cmr_gross']}: {number(gross, spec.decimal)}",
    ]


def _origin(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    origin = doc.overrides.origin or spec.lines[0].origin
    return [
        f"{t['coo']} {t['number']} C-{spec.invoice_number}",
        f"{t['exporter']}: {spec.seller.name}, {spec.seller.country}",
        f"{t['consignee']}: {spec.buyer.name}, {spec.buyer.country}",
        f"{t['country_of_origin']}: {origin}",
        f"{t['invoice_ref']} {spec.invoice_number}",
        *(line.description for line in spec.lines),
    ]


def _freight(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    return [
        f"{t['freight']} {t['number']} F-{spec.invoice_number}",
        f"{t['transport']}: {spec.incoterm_place} - {spec.buyer.address}",
        f"{t['invoice_ref']} {spec.invoice_number}",
        f"{t['total']} {spec.currency} {number(doc.amount or Decimal(0), spec.decimal)}",
    ]


def _atr(spec: PacketSpec, doc: Document, t: dict[str, str]) -> list[str]:
    return [
        f"{t['atr']} {t['number']} A {spec.invoice_number}",
        f"{t['exporter']}: {spec.seller.name}, {spec.seller.country}",
        f"{t['consignee']}: {spec.buyer.name}, {spec.buyer.country}",
        f"{t['invoice_ref']} {spec.invoice_number}",
    ]


RENDERERS: dict[str, Callable[[PacketSpec, Document, dict[str, str]], list[str]]] = {
    "commercial_invoice": _invoice, "packing_list": _packing_list, "cmr": _cmr,
    "certificate_of_origin": _origin, "freight_invoice": _freight, "atr": _atr,
}  # fmt: skip


def render_pdf(pages: list[list[str]]) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    font = _font()
    for lines in pages:
        pdf.setFont(font, 9)
        for index, text in enumerate(lines):
            pdf.drawString(48, A4[1] - 72 - 18 * index, text)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def degrade(pdf: bytes) -> bytes:
    """A 'scan': rendered at 110 dpi, slightly rotated and blurred, saved as an image PDF."""
    document = pdfium.PdfDocument(pdf)
    images = []
    for index in range(len(document)):
        bitmap = document[index].render(scale=110 / 72)
        image = bitmap.to_pil().convert("L").rotate(0.8, expand=True, fillcolor=255)
        images.append(image.filter(ImageFilter.GaussianBlur(0.6)).convert("RGB"))
    document.close()
    out = io.BytesIO()
    first, *rest = images
    first.save(
        out, format="PDF", save_all=True, append_images=rest, resolution=110,
        creationDate=FIXED_DATE, modDate=FIXED_DATE,
    )  # fmt: skip
    return out.getvalue()


def render_files(spec: PacketSpec) -> dict[str, bytes]:
    """file name -> bytes; documents sharing a file name become pages of one PDF."""
    pages: dict[str, list[list[str]]] = {}
    scans: dict[str, bool] = {}
    for doc in spec.documents:
        lines = RENDERERS[doc.type](spec, doc, LABELS[doc.language])
        pages.setdefault(doc.file, []).append(lines)
        scans[doc.file] = scans.get(doc.file, False) or doc.scan
    files = {}
    for name, file_pages in pages.items():
        pdf = render_pdf(file_pages)
        files[name] = degrade(pdf) if scans[name] else pdf
    return files
