"""OCR comparison (ARCHITECTURE.md §8.1): a vision LLM reading page images as an OcrProvider.

An experiment, used only by the corpus runner (``--ocr provider:model``), so production
keeps one path until the comparison decides. Each page is rendered as PNG and the model
returns its text lines in reading order with a box (fractions of the page). The call is
recorded like every other one. Vision models give no per-line confidence, so lines carry
none; their boxes are coarse (citations highlight roughly, text is what matters here).
"""

import asyncio
import base64
import hashlib

from pydantic import BaseModel, ConfigDict, Field

from docuai.facts.layout import MediaType
from docuai.ingest.ocr import OcrLine, OcrPage, OcrResult
from docuai.ingest.pdf import render_page_png
from docuai.jobs.pipeline import LlmRole
from docuai.llm.interface import Effort, GenerationParams, ImagePart, TextPart

SYSTEM = """You transcribe one page image of a business document, for OCR.

Return every line of text on the page, top to bottom and left to right, exactly as printed:
the same characters, numbers, spelling and language. Do not translate, correct or
summarise. A table row is one line, its cells in order separated by " | ". Skip
signatures and pure graphics. For each line give its box as fractions of the page width
and height (0 = left or top, 1 = right or bottom)."""
PARAMS = GenerationParams(max_output_tokens=16000)
DPI = 150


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


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)


class VisionOcr:
    def __init__(self, role: LlmRole, effort: Effort | None = None) -> None:
        self._role = role
        self._params = PARAMS.model_copy(update={"effort": effort})
        self.name = f"vision:{role.model}"

    async def read(
        self, data: bytes, media_type: MediaType, *, sha256: str, pages: tuple[int, ...]
    ) -> OcrResult:
        results = await asyncio.gather(*(self._page(data, media_type, n) for n in pages))
        return OcrResult(provider="vision", model=self._role.model, pages=tuple(results))

    async def _page(self, data: bytes, media_type: MediaType, number: int) -> OcrPage:
        png = await asyncio.to_thread(render_page_png, data, media_type, number, DPI)
        image = ImagePart(
            media_type="image/png",
            data_base64=base64.b64encode(png).decode("ascii"),
            sha256=hashlib.sha256(png).hexdigest(),
        )
        answer, _ = await self._role.client.structured(
            model=self._role.model,
            system=SYSTEM,
            user=(image, TextPart(text=f"Page {number}.")),
            response_model=VisionPage,
            params=self._params,
        )
        lines = []
        for line in answer.lines:
            b = line.box
            left, top, right, bottom = map(_clamp, (b.left, b.top, b.right, b.bottom))
            polygon = ((left, top), (right, top), (right, bottom), (left, bottom))
            lines.append(OcrLine(text=line.text, polygon=polygon if right > left else ()))
        return OcrPage(number=number, lines=tuple(lines))
