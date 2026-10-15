"""Mistral OCR adapter (POST /v1/ocr), ported from the old batch/ocr.py call and bbox code.

The whole file is sent inline (base64 data URL), with only the pages that need OCR.
Responses are recorded and replayed (core/recording.py). Geometry: Mistral returns
block-level boxes in page pixels; a block's text lines share its box, split evenly
by height. Without blocks, lines come from the page markdown with no polygon.
The exact response shape is to be confirmed on the first live call (docs/open-inputs.md).
"""

import base64
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser

import httpx
from pydantic import JsonValue, SecretStr

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.ingest.models import MediaType, Point
from docuai.ingest.ocr import OcrLine, OcrPage, OcrResult

type Json = dict[str, JsonValue]


class MistralOcr:
    name = "mistral"

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        model: str,
        base_url: str,
        recorder: Recorder,
        mode: RecordingMode,
        retry: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._recorder = recorder
        self._mode = mode
        self._retry = retry or RetryPolicy()
        self._transport = transport

    async def read(
        self, data: bytes, media_type: MediaType, *, sha256: str, pages: tuple[int, ...]
    ) -> OcrResult:
        request: JsonValue = {
            "provider": self.name,
            "model": self.model,
            "file_sha256": sha256,
            "pages": list(pages),
            "options": {"include_blocks": True, "table_format": "html"},
        }
        response = await recorded_call(
            self._recorder,
            self._mode,
            kind="ocr",
            request=request,
            call=lambda: self._call(data, media_type, pages),
        )
        return OcrResult(provider=self.name, model=self.model, pages=parse_response(response))

    async def _call(self, data: bytes, media_type: MediaType, pages: tuple[int, ...]) -> JsonValue:
        if self._api_key is None:
            raise ProviderError("MISTRAL_API_KEY is not set (see docs/open-inputs.md)")
        encoded = base64.b64encode(data).decode("ascii")
        document: Json = (
            {"type": "document_url", "document_url": f"data:{media_type};base64,{encoded}"}
            if media_type == "application/pdf"
            else {"type": "image_url", "image_url": f"data:{media_type};base64,{encoded}"}
        )
        body: Json = {
            "model": self.model,
            "document": document,
            "include_image_base64": False,
            "include_blocks": True,
            "table_format": "html",
        }
        if media_type == "application/pdf":
            body["pages"] = [number - 1 for number in pages]  # the API counts from 0
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        async with httpx.AsyncClient(transport=self._transport) as client:
            response = await with_retries(
                self._retry,
                lambda: client.post(
                    f"{self._base_url}/ocr",
                    json=body,
                    headers=headers,
                    timeout=self._retry.call_timeout_s,
                ),
            )
        parsed: JsonValue = response.json()
        return parsed


def parse_response(response: JsonValue) -> tuple[OcrPage, ...]:
    pages = response.get("pages") if isinstance(response, dict) else None
    if not isinstance(pages, list):
        raise ProviderError("OCR response has no pages")
    return tuple(_page(page) for page in pages if isinstance(page, dict))


def _page(page: Json) -> OcrPage:
    index = page.get("index")
    number = (index if isinstance(index, int) else 0) + 1
    width, height = _dimensions(page.get("dimensions"))
    blocks = page.get("blocks")
    lines: list[OcrLine] = []
    if isinstance(blocks, list) and blocks and width and height:
        for block in blocks:
            if isinstance(block, dict):
                lines.extend(_block_lines(block, width, height))
    else:
        markdown = page.get("markdown")
        if isinstance(markdown, str):
            lines = [OcrLine(text=text) for text in _text_lines(markdown)]
    return OcrPage(number=number, lines=tuple(lines))


def _block_lines(block: Json, width: float, height: float) -> list[OcrLine]:
    content = block.get("content", block.get("text"))
    if not isinstance(content, str):
        return []
    texts = _text_lines(content)
    box = _bbox(block)
    confidence = _confidence(block)
    if not texts:
        return []
    if box is None:
        return [OcrLine(text=text, confidence=confidence) for text in texts]
    x0, y0, x1, y1 = box
    step = (y1 - y0) / len(texts)
    return [
        OcrLine(
            text=text,
            polygon=_polygon(x0, y0 + step * n, x1, y0 + step * (n + 1), width, height),
            confidence=confidence,
        )
        for n, text in enumerate(texts)
    ]


def _text_lines(content: str) -> list[str]:
    """Plain lines; an HTML table becomes one line per row, cells joined by ' | '."""
    if "<table" in content:
        parser = _TableRows()
        parser.feed(content)
        return [" | ".join(row) for row in parser.rows if any(cell for cell in row)]
    return [line.strip() for line in content.splitlines() if line.strip()]


class _TableRows(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in {"td", "th"}:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self.rows:
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _dimensions(value: JsonValue) -> tuple[float, float]:
    if isinstance(value, dict):
        width, height = value.get("width"), value.get("height")
        if isinstance(width, int | float) and isinstance(height, int | float):
            return float(width), float(height)
    return 0.0, 0.0


def _bbox(block: Json) -> tuple[float, float, float, float] | None:
    """Accepts x0/y0/x1/y1 or top_left_x/y + bottom_right_x/y, at block level or under 'bbox'."""
    source = block.get("bbox") if isinstance(block.get("bbox"), dict) else block
    if not isinstance(source, dict):
        return None
    for keys in (
        ("x0", "y0", "x1", "y1"),
        ("top_left_x", "top_left_y", "bottom_right_x", "bottom_right_y"),
    ):
        values = [source.get(key) for key in keys]
        if all(isinstance(v, int | float) for v in values):
            x0, y0, x1, y1 = (float(v) for v in values if isinstance(v, int | float))
            return x0, y0, x1, y1
    return None


def _confidence(block: Json) -> Decimal | None:
    scores = block.get("confidence_scores")
    value = scores.get("average_content_confidence_score") if isinstance(scores, dict) else None
    value = block.get("confidence") if value is None else value
    try:
        return Decimal(str(value)).quantize(Decimal("0.001")) if value is not None else None
    except InvalidOperation:
        return None


def _polygon(
    x0: float, y0: float, x1: float, y1: float, width: float, height: float
) -> tuple[Point, ...]:
    def norm(x: float, y: float) -> Point:
        return (round(min(max(x / width, 0.0), 1.0), 6), round(min(max(y / height, 0.0), 1.0), 6))

    return (norm(x0, y0), norm(x1, y0), norm(x1, y1), norm(x0, y1))
