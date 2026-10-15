"""Layout facts (ARCHITECTURE.md §6.1): source files, pages and layout lines.

Ingest produces them; extraction cites them; they live in facts so every stage can read them.

Geometry is normalised to 0..1 in the page's unrotated coordinate space; ``rotation``
tells the viewer how to turn the page. A layout line is the unit extraction cites.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

type MediaType = Literal["application/pdf", "image/png", "image/jpeg"]
type TextSource = Literal["native", "ocr"]
type Point = tuple[float, float]


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceFile(_Frozen):
    file_id: str  # f"file-{sha256[:24]}": the same bytes are the same file everywhere
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    filename: str
    media_type: MediaType
    size: int = Field(ge=0)
    storage_key: str


class Token(_Frozen):
    token_id: str
    text: str
    polygon: tuple[Point, ...]


class LayoutLine(_Frozen):
    line_id: str  # f"{page_id}:L{n}"
    page_id: str
    text: str
    polygon: tuple[Point, ...]
    tokens: tuple[Token, ...] = ()
    confidence: Decimal | None = None  # OCR only; native text is exact


class Page(_Frozen):
    page_id: str  # f"{sha256}:{n}" (§6.1), n is 1-based
    file_id: str
    number: int = Field(ge=1)
    width: Decimal  # points (PDF) or pixels (image), unrotated
    height: Decimal
    rotation: int = Field(default=0, ge=0, lt=360)
    text_source: TextSource
    needs_ocr: bool
    lines: tuple[LayoutLine, ...] = ()


class IngestedFile(_Frozen):
    file: SourceFile
    pages: tuple[Page, ...]

    @property
    def pages_needing_ocr(self) -> tuple[int, ...]:
        return tuple(page.number for page in self.pages if page.needs_ocr)
