"""OCR behind one interface (ARCHITECTURE.md §8.1): pages that need it get layout lines.

Providers return lines with polygons (normalised 0..1) and confidence. A provider that
can't place a line returns it with an empty polygon; citations to it then highlight
nothing rather than the wrong place.
"""

from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from docuai.ingest.models import IngestedFile, LayoutLine, MediaType, Point


class OcrLine(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    polygon: tuple[Point, ...] = ()
    confidence: Decimal | None = None


class OcrPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int  # 1-based, as in Page.number
    lines: tuple[OcrLine, ...]


class OcrResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    model: str
    pages: tuple[OcrPage, ...]


class OcrProvider(Protocol):
    name: str

    async def read(
        self, data: bytes, media_type: MediaType, *, sha256: str, pages: tuple[int, ...]
    ) -> OcrResult:
        """OCR the given 1-based pages of the file."""
        ...


async def apply_ocr(ingested: IngestedFile, data: bytes, provider: OcrProvider) -> IngestedFile:
    """Fill the layout lines of every page that needs OCR. Native pages are untouched."""
    wanted = ingested.pages_needing_ocr
    if not wanted:
        return ingested
    result = await provider.read(
        data, ingested.file.media_type, sha256=ingested.file.sha256, pages=wanted
    )
    by_number = {page.number: page for page in result.pages}
    pages = []
    for page in ingested.pages:
        ocr = by_number.get(page.number)
        if not page.needs_ocr or ocr is None:
            pages.append(page)
            continue
        lines = tuple(
            LayoutLine(
                line_id=f"{page.page_id}:L{index}",
                page_id=page.page_id,
                text=line.text,
                polygon=line.polygon,
                confidence=line.confidence,
            )
            for index, line in enumerate((ln for ln in ocr.lines if ln.text.strip()), start=1)
        )
        pages.append(page.model_copy(update={"lines": lines, "needs_ocr": False}))
    return ingested.model_copy(update={"pages": tuple(pages)})
