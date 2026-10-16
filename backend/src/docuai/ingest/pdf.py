"""Pages and native layout lines from PDFs and images, via PDFium (pypdfium2) and Pillow.

Native PDF text gives exact text and word coordinates, so no OCR is needed for it
(ARCHITECTURE.md §8.1). Pages without a usable text layer (too few words, or text the
PDF can't map to real characters) are marked ``needs_ocr``; the OCR stage fills their
lines. Coordinates are normalised to the page's unrotated crop box. CPU-bound: call in
a thread. PDFium and Pillow are permissively licensed (replaced PyMuPDF, AGPL).
"""

import io
import threading
from decimal import Decimal

import pypdfium2 as pdfium
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict

from docuai.facts.layout import LayoutLine, MediaType, Page, Point, Token

_MAGIC: tuple[tuple[bytes, MediaType], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


class UnreadableFileError(ValueError):
    """The bytes are not a PDF/PNG/JPEG we can open (corrupt, encrypted, other format)."""


class TextLayerPolicy(BaseModel):
    """When a page's own text layer is good enough to skip OCR."""

    model_config = ConfigDict(frozen=True)

    min_words: int = 10
    max_unreadable_ratio: Decimal = Decimal("0.02")


def sniff_media_type(data: bytes) -> MediaType | None:
    """The media type from the file's magic bytes; the filename is not trusted."""
    head = data[:16].lstrip()
    return next((media for magic, media in _MAGIC if head.startswith(magic)), None)


# PDFium is not thread-safe, and ingest runs in worker threads (asyncio.to_thread):
# every PDFium call holds this lock. Without it, parallel files fail as "Data format error".
_PDFIUM = threading.Lock()
_UNREADABLE = {chr(0xFFFD)}  # the replacement character: text the PDF could not map
_LINE_BREAKS = {"\r", "\n"}

type Box = tuple[float, float, float, float]  # left, bottom, right, top (PDF space)


def read_pages(
    data: bytes,
    media_type: MediaType,
    *,
    sha256: str,
    file_id: str,
    policy: TextLayerPolicy | None = None,
) -> tuple[Page, ...]:
    policy = policy or TextLayerPolicy()
    if media_type != "application/pdf":
        width, height = _image_size(data)
        return (
            Page(
                page_id=f"{sha256}:1",
                file_id=file_id,
                number=1,
                width=Decimal(width),
                height=Decimal(height),
                text_source="ocr",
                needs_ocr=True,
            ),
        )
    with _PDFIUM:
        document = _open_pdf(data)
        try:
            return tuple(
                _pdf_page(document[i], number=i + 1, sha256=sha256, file_id=file_id, policy=policy)
                for i in range(len(document))
            )
        except pdfium.PdfiumError as exc:
            raise UnreadableFileError(str(exc)) from exc
        finally:
            document.close()


def render_page_png(data: bytes, media_type: MediaType, number: int, dpi: int = 200) -> bytes:
    """Render one page (1-based) as PNG, upright, for OCR and vision models."""
    out = io.BytesIO()
    if media_type != "application/pdf":
        with Image.open(io.BytesIO(data)) as image:
            image.save(out, format="PNG")
        return out.getvalue()
    with _PDFIUM:
        document = _open_pdf(data)
        try:
            bitmap = document[number - 1].render(scale=dpi / 72)
            bitmap.to_pil().save(out, format="PNG")
        finally:
            document.close()
    return out.getvalue()


def _open_pdf(data: bytes) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise UnreadableFileError("the file is password protected") from exc
        raise UnreadableFileError(str(exc)) from exc


def _image_size(data: bytes) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()  # decode fully: a truncated or corrupt image fails here
            width, height = image.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise UnreadableFileError(str(exc)) from exc
    return width, height


def _pdf_page(
    page: pdfium.PdfPage, *, number: int, sha256: str, file_id: str, policy: TextLayerPolicy
) -> Page:
    page_id = f"{sha256}:{number}"
    crop = page.get_cropbox()
    lines = _layout_lines(page, page_id, crop)
    words = [token for line in lines for token in line.tokens]
    text = "".join(token.text for token in words)
    unreadable = sum(1 for char in text if char in _UNREADABLE or not char.isprintable())
    usable = len(words) >= policy.min_words and (
        not text or Decimal(unreadable) / Decimal(len(text)) <= policy.max_unreadable_ratio
    )
    left, bottom, right, top = crop
    return Page(
        page_id=page_id,
        file_id=file_id,
        number=number,
        width=_decimal(right - left),
        height=_decimal(top - bottom),
        rotation=page.get_rotation() % 360,
        text_source="native" if usable else "ocr",
        needs_ocr=not usable,
        lines=lines if usable else (),
    )


def _layout_lines(page: pdfium.PdfPage, page_id: str, crop: Box) -> tuple[LayoutLine, ...]:
    """Characters -> words (split on spaces) -> lines (split on PDFium's line breaks)."""
    textpage = page.get_textpage()
    try:
        count = textpage.count_chars()
        text = textpage.get_text_range(0, count) if count else ""
        aligned = len(text) == count  # one char per index unless surrogate pairs appear
        lines: list[list[tuple[str, Box]]] = [[]]  # words of each line: (text, box)
        word: list[tuple[str, Box]] = []

        def end_word() -> None:
            boxes = [box for _, box in word if box[2] > box[0] or box[3] > box[1]]
            if word and boxes:
                lines[-1].append(("".join(char for char, _ in word), _union(boxes)))
            word.clear()

        for index in range(count):
            char = text[index] if aligned else textpage.get_text_range(index, 1)
            if char in _LINE_BREAKS:
                end_word()
                if lines[-1]:
                    lines.append([])
            elif char.isspace():
                end_word()
            else:
                word.append((char, textpage.get_charbox(index)))
        end_word()
    finally:
        textpage.close()
    return tuple(
        _line(page_id, number, words, crop)
        for number, words in enumerate((w for w in lines if w), start=1)
    )


def _line(page_id: str, number: int, words: list[tuple[str, Box]], crop: Box) -> LayoutLine:
    line_id = f"{page_id}:L{number}"
    tokens = tuple(
        Token(token_id=f"{line_id}:w{n}", text=text, polygon=_polygon(box, crop))
        for n, (text, box) in enumerate(words, start=1)
    )
    return LayoutLine(
        line_id=line_id,
        page_id=page_id,
        text=" ".join(text for text, _ in words),
        polygon=_polygon(_union([box for _, box in words]), crop),
        tokens=tokens,
    )


def _union(boxes: list[Box]) -> Box:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def _polygon(box: Box, crop: Box) -> tuple[Point, ...]:
    """PDF space (origin bottom-left) -> normalised 0..1 with the origin top-left."""
    left, bottom, right, top = crop
    width, height = right - left, top - bottom

    def norm(x: float, y: float) -> Point:
        nx = (x - left) / width if width else 0.0
        ny = (top - y) / height if height else 0.0
        return (round(min(max(nx, 0.0), 1.0), 6), round(min(max(ny, 0.0), 1.0), 6))

    x0, y0, x1, y1 = box
    return (norm(x0, y1), norm(x1, y1), norm(x1, y0), norm(x0, y0))


def _decimal(value: float) -> Decimal:
    return Decimal(str(round(value, 3)))
