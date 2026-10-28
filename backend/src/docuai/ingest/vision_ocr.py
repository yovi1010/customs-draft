"""OCR by a vision model reading page images (ARCHITECTURE.md §8.1, the production OCR).

Each page that needs OCR is rendered as PNG and the model (the ``ocr`` role, Claude Haiku
5.5 by default) returns its text lines in reading order, each with a box as fractions of
the page. Calls go through the LLM client, so they are recorded and cached like every
other call; the request is kept byte-identical to the 2026-10 experiment
(``tools/vision_ocr.py``) so its recordings replay. Vision models give no per-line
confidence, so lines carry none. Their boxes are estimates: citations highlight roughly,
and a line without a usable box gets no polygon (its citations highlight nothing).
"""

import asyncio
import base64
import hashlib
import io
from collections.abc import Sequence

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docuai.facts.layout import MediaType, Point
from docuai.ingest.ocr import OcrLine, OcrPage, OcrResult
from docuai.ingest.pdf import render_page_png
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import Effort, GenerationParams, ImagePart, TextPart

SYSTEM = """You transcribe one page image of a business document, for OCR.

Return every line of text on the page, top to bottom and left to right, exactly as printed:
the same characters, numbers, spelling and language. Do not translate, correct or
summarise. A table row is one line, its cells in order separated by " | ". Skip
signatures and pure graphics. For each line give its box as fractions of the page width
and height (0 = left or top, 1 = right or bottom)."""
PARAMS = GenerationParams(max_output_tokens=16000)
DPI = 150
# A photo larger than this (long edge, pixels) is scaled down before it is sent: providers
# limit the image size and downscale large images themselves anyway.
MAX_EDGE = 2600
SCALED_EDGE = 2000
# A second look's zoomed view of one value: the page around its line, rendered finer.
ZOOM_DPI = 300
CROP_MARGIN = (0.15, 0.05)  # around the line, fractions of the page width and height
CROP_MIN_WIDTH = 0.4


# The answer models keep their names and have no docstrings: both are part of the schema,
# so of the recording key.
class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Box(_Answer):
    left: float = Field(description="Left edge, fraction of the page width.")
    top: float = Field(description="Top edge, fraction of the page height.")
    right: float
    bottom: float


class VisionLine(_Answer):
    text: str
    box: Box


class VisionPage(_Answer):
    lines: list[VisionLine] = Field(description="Every text line, in reading order.")


class VisionOcr:
    """An ``OcrProvider`` that asks a vision model to transcribe each page image."""

    def __init__(self, client: LlmClient, model: str, effort: Effort | None = None) -> None:
        self._client = client
        self._model = model
        self._params = PARAMS.model_copy(update={"effort": effort})
        self.name = f"vision:{model}"

    async def read(
        self, data: bytes, media_type: MediaType, *, sha256: str, pages: tuple[int, ...]
    ) -> OcrResult:
        read = await asyncio.gather(*(self._page(data, media_type, n) for n in pages))
        return OcrResult(
            provider="vision",
            model=self._model,
            pages=tuple(page for page, _ in read),
            traces=tuple(trace for _, trace in read),
        )

    async def _page(
        self, data: bytes, media_type: MediaType, number: int
    ) -> tuple[OcrPage, CallTrace]:
        image = await page_image(data, media_type, number)
        answer, trace = await self._client.structured(
            model=self._model,
            system=SYSTEM,
            user=(image, TextPart(text=f"Page {number}.")),
            response_model=VisionPage,
            params=self._params,
        )
        lines = tuple(OcrLine(text=line.text, polygon=polygon(line.box)) for line in answer.lines)
        return OcrPage(number=number, lines=lines), trace


async def page_image(data: bytes, media_type: MediaType, number: int) -> ImagePart:
    """One page (1-based) as the PNG image part a vision model reads."""
    png = await asyncio.to_thread(_render, data, media_type, number)
    return ImagePart(
        media_type="image/png",
        data_base64=base64.b64encode(png).decode("ascii"),
        sha256=hashlib.sha256(png).hexdigest(),
    )


def _render(data: bytes, media_type: MediaType, number: int) -> bytes:
    png = render_page_png(data, media_type, number, DPI)
    with Image.open(io.BytesIO(png)) as image:
        if max(image.size) <= MAX_EDGE:
            return png
        image.thumbnail((SCALED_EDGE, SCALED_EDGE))
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()


def polygon(box: Box) -> tuple[Point, ...]:
    """The box as a polygon (clamped to the page); none when the box is empty or inverted."""
    left, top, right, bottom = (_clamp(v) for v in (box.left, box.top, box.right, box.bottom))
    if right <= left or bottom <= top:
        return ()
    return ((left, top), (right, top), (right, bottom), (left, bottom))


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)


async def region_image(
    data: bytes, media_type: MediaType, number: int, area: Sequence[Point]
) -> ImagePart | None:
    """The page around ``area`` (a line's polygon), rendered finer: a zoomed view for a
    second look. None when the area is empty."""
    if len(area) < 3:
        return None
    png = await asyncio.to_thread(_crop, data, media_type, number, area)
    return ImagePart(
        media_type="image/png",
        data_base64=base64.b64encode(png).decode("ascii"),
        sha256=hashlib.sha256(png).hexdigest(),
    )


def _crop(data: bytes, media_type: MediaType, number: int, area: Sequence[Point]) -> bytes:
    xs, ys = [x for x, _ in area], [y for _, y in area]
    left, right = _clamp(min(xs) - CROP_MARGIN[0]), _clamp(max(xs) + CROP_MARGIN[0])
    if right - left < CROP_MIN_WIDTH:
        left = _clamp(min(left, 1 - CROP_MIN_WIDTH))
        right = _clamp(left + CROP_MIN_WIDTH)
    top, bottom = _clamp(min(ys) - CROP_MARGIN[1]), _clamp(max(ys) + CROP_MARGIN[1])
    png = render_page_png(data, media_type, number, ZOOM_DPI)
    with Image.open(io.BytesIO(png)) as page:
        width, height = page.size
        box = (int(left * width), int(top * height), int(right * width), int(bottom * height))
        region = page.crop(box)
        region.thumbnail((SCALED_EDGE, SCALED_EDGE))
        out = io.BytesIO()
        region.save(out, format="PNG")
        return out.getvalue()
