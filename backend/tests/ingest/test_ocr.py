"""The vision page reader (ingest/vision_ocr.py) with a scripted model, and apply_ocr."""

import base64
import io
import json
from pathlib import Path

import pytest
from pdf_fixtures import blank_pdf, png_bytes
from PIL import Image

from docuai.core.recording import FileRecorder, RecordingMissingError, RecordingMode
from docuai.ingest.ocr import apply_ocr
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.ingest.vision_ocr import (
    MAX_EDGE,
    SCALED_EDGE,
    SYSTEM,
    Box,
    VisionOcr,
    page_image,
    polygon,
)
from docuai.llm.client import LlmClient
from docuai.llm.interface import ImagePart, LlmCompletion, LlmRequest, TextPart, Usage


def _line(text: str, left: float, top: float, right: float, bottom: float) -> dict[str, object]:
    return {"text": text, "box": {"left": left, "top": top, "right": right, "bottom": bottom}}


ANSWER = {
    "lines": [
        _line("COMMERCIAL INVOICE", 0.1, 0.05, 0.5, 0.07),
        _line("Ball valve DN50 | 240 PCS", -0.2, 0.2, 1.4, 0.22),
        _line("no box", 0, 0, 0, 0),
        _line("   ", 0.1, 0.3, 0.2, 0.31),
    ]
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "effort"})

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage(input_tokens=9))


def reader(tmp_path: Path, mode: RecordingMode = RecordingMode.LIVE) -> tuple[VisionOcr, Scripted]:
    provider = Scripted()
    client = LlmClient(provider, FileRecorder(tmp_path / "rec"), mode)
    return VisionOcr(client, "vision-model"), provider


async def test_each_page_is_one_call_with_its_image(tmp_path: Path) -> None:
    ocr, provider = reader(tmp_path)
    result = await ocr.read(blank_pdf(2), "application/pdf", sha256="a" * 64, pages=(1, 2))
    assert [p.number for p in result.pages] == [1, 2]
    assert len(provider.requests) == 2
    request = provider.requests[0]
    assert request.system == SYSTEM
    image, text = request.user
    assert isinstance(image, ImagePart)
    assert image.media_type == "image/png"
    assert text == TextPart(text="Page 1.")
    assert len(result.traces) == 2
    assert result.traces[0].model == "vision-model"


async def test_boxes_become_clamped_polygons_and_bad_boxes_none(tmp_path: Path) -> None:
    ocr, _ = reader(tmp_path)
    result = await ocr.read(png_bytes(), "image/png", sha256="b" * 64, pages=(1,))
    lines = result.pages[0].lines
    assert lines[0].polygon == ((0.1, 0.05), (0.5, 0.05), (0.5, 0.07), (0.1, 0.07))
    assert lines[1].polygon == ((0.0, 0.2), (1.0, 0.2), (1.0, 0.22), (0.0, 0.22))
    assert lines[2].polygon == ()
    assert all(line.confidence is None for line in lines)


def test_inverted_box_has_no_polygon() -> None:
    assert polygon(Box(left=0.5, top=0.4, right=0.6, bottom=0.3)) == ()


async def test_replay_uses_the_recording_and_a_miss_fails_loudly(tmp_path: Path) -> None:
    ocr, _ = reader(tmp_path)
    first = await ocr.read(blank_pdf(), "application/pdf", sha256="c" * 64, pages=(1,))
    replay, provider = reader(tmp_path, RecordingMode.REPLAY)
    again = await replay.read(blank_pdf(), "application/pdf", sha256="c" * 64, pages=(1,))
    assert again.pages == first.pages
    assert provider.requests == []
    assert again.traces[0].replayed
    with pytest.raises(RecordingMissingError):
        await replay.read(png_bytes(40, 30), "image/png", sha256="d" * 64, pages=(1,))


def _size(image: ImagePart) -> tuple[int, int]:
    with Image.open(io.BytesIO(base64.b64decode(image.data_base64))) as decoded:
        return decoded.size


async def test_large_photos_are_scaled_down() -> None:
    assert _size(await page_image(png_bytes(MAX_EDGE, 1000), "image/png", 1)) == (MAX_EDGE, 1000)
    scaled = _size(await page_image(png_bytes(MAX_EDGE * 2, 1000), "image/png", 1))
    assert max(scaled) == SCALED_EDGE


async def test_apply_ocr_fills_scanned_pages_only(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path / "files")
    data = blank_pdf(2)
    ingested = await ingest_file(data, "scan.pdf", storage)
    ocr, _ = reader(tmp_path)
    filled, traces = await apply_ocr(ingested, data, ocr)
    assert filled.pages_needing_ocr == ()
    assert len(traces) == 2
    first = filled.pages[0]
    assert first.text_source == "ocr"
    assert first.lines[0].line_id == f"{first.page_id}:L1"
    assert [line.text for line in first.lines] == [
        "COMMERCIAL INVOICE",
        "Ball valve DN50 | 240 PCS",
        "no box",
    ]
