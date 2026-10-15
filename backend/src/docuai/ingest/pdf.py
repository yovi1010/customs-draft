"""Pages and native layout lines from PDFs and images, via PyMuPDF (CPU-bound: call in a thread).

Native PDF text gives exact text and word coordinates, so no OCR is needed for it
(ARCHITECTURE.md §8.1). Pages without a usable text layer are marked ``needs_ocr``;
the OCR stage fills their lines later. Coordinates are normalised to the page's
unrotated cropbox, which is how PyMuPDF reports words whatever the page rotation.
"""

from decimal import Decimal

import pymupdf
from pydantic import BaseModel, ConfigDict

from docuai.facts.layout import LayoutLine, MediaType, Page, Point, Token

_MAGIC: tuple[tuple[bytes, MediaType], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
# Every way PyMuPDF reports a file it can't read: its own error types and MuPDF's.
_PYMUPDF_ERRORS = (pymupdf.FileDataError, pymupdf.mupdf.FzErrorBase, RuntimeError, ValueError)
_UNREADABLE = {chr(0xFFFD)}  # the replacement character: text the PDF could not map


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


def read_pages(
    data: bytes,
    media_type: MediaType,
    *,
    sha256: str,
    file_id: str,
    policy: TextLayerPolicy | None = None,
) -> tuple[Page, ...]:
    policy = policy or TextLayerPolicy()
    try:
        return _read_pages(data, media_type, sha256=sha256, file_id=file_id, policy=policy)
    except UnreadableFileError:
        raise
    except _PYMUPDF_ERRORS as exc:
        raise UnreadableFileError(str(exc)) from exc


def _read_pages(
    data: bytes, media_type: MediaType, *, sha256: str, file_id: str, policy: TextLayerPolicy
) -> tuple[Page, ...]:
    with pymupdf.open(stream=data, filetype=media_type.split("/")[1]) as document:
        if document.needs_pass:
            raise UnreadableFileError("the file is password protected")
        if media_type != "application/pdf":
            pixmap = pymupdf.Pixmap(data)  # pixel size; the opened page is in 96-dpi points
            return (_image_page(pixmap.width, pixmap.height, sha256=sha256, file_id=file_id),)
        return tuple(
            _pdf_page(document[i], number=i + 1, sha256=sha256, file_id=file_id, policy=policy)
            for i in range(document.page_count)
        )


def render_page_png(data: bytes, media_type: MediaType, number: int, dpi: int = 200) -> bytes:
    """Render one page (1-based) as PNG, upright, for OCR and vision models."""
    with pymupdf.open(stream=data, filetype=media_type.split("/")[1]) as document:
        pixmap = document[number - 1].get_pixmap(dpi=dpi)
        return bytes(pixmap.tobytes("png"))


def _image_page(width: int, height: int, *, sha256: str, file_id: str) -> Page:
    return Page(
        page_id=f"{sha256}:1",
        file_id=file_id,
        number=1,
        width=Decimal(width),
        height=Decimal(height),
        text_source="ocr",
        needs_ocr=True,
    )


def _pdf_page(
    page: pymupdf.Page, *, number: int, sha256: str, file_id: str, policy: TextLayerPolicy
) -> Page:
    page_id = f"{sha256}:{number}"
    box = page.cropbox
    lines = _layout_lines(page, page_id, box)
    words = [token for line in lines for token in line.tokens]
    text = "".join(token.text for token in words)
    unreadable = sum(1 for char in text if char in _UNREADABLE or not char.isprintable())
    usable = len(words) >= policy.min_words and (
        not text or Decimal(unreadable) / Decimal(len(text)) <= policy.max_unreadable_ratio
    )
    return Page(
        page_id=page_id,
        file_id=file_id,
        number=number,
        width=_decimal(box.width),
        height=_decimal(box.height),
        rotation=page.rotation % 360,
        text_source="native" if usable else "ocr",
        needs_ocr=not usable,
        lines=lines if usable else (),
    )


def _layout_lines(page: pymupdf.Page, page_id: str, box: pymupdf.Rect) -> tuple[LayoutLine, ...]:
    """Group PyMuPDF words by (block, line), in the page's reading order."""
    grouped: dict[tuple[int, int], list[tuple[float, float, float, float, str]]] = {}
    words_raw: list[tuple[float, float, float, float, str, int, int, int]] = page.get_text("words")
    for x0, y0, x1, y1, word, block, line, _ in words_raw:
        grouped.setdefault((int(block), int(line)), []).append(
            (float(x0), float(y0), float(x1), float(y1), str(word))
        )
    lines: list[LayoutLine] = []
    for index, words in enumerate(grouped.values(), start=1):
        line_id = f"{page_id}:L{index}"
        tokens = tuple(
            Token(
                token_id=f"{line_id}:w{n}",
                text=word,
                polygon=_polygon(x0, y0, x1, y1, box),
            )
            for n, (x0, y0, x1, y1, word) in enumerate(words, start=1)
        )
        lines.append(
            LayoutLine(
                line_id=line_id,
                page_id=page_id,
                text=" ".join(token.text for token in tokens),
                polygon=_polygon(
                    min(w[0] for w in words),
                    min(w[1] for w in words),
                    max(w[2] for w in words),
                    max(w[3] for w in words),
                    box,
                ),
                tokens=tokens,
            )
        )
    return tuple(lines)


def _polygon(x0: float, y0: float, x1: float, y1: float, box: pymupdf.Rect) -> tuple[Point, ...]:
    def norm(x: float, y: float) -> Point:
        nx = (x - box.x0) / box.width if box.width else 0.0
        ny = (y - box.y0) / box.height if box.height else 0.0
        return (round(min(max(nx, 0.0), 1.0), 6), round(min(max(ny, 0.0), 1.0), 6))

    return (norm(x0, y0), norm(x1, y0), norm(x1, y1), norm(x0, y1))


def _decimal(value: float) -> Decimal:
    return Decimal(str(round(value, 3)))
