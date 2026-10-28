"""The second look (extract/second_look.py): which values, what the model sees, what is kept."""

import json
from pathlib import Path

from builders import obs
from pdf_fixtures import png_bytes

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.evidence import DocumentPages
from docuai.extract.second_look import pages_of, second_look, values_to_check
from docuai.facts.layout import Page
from docuai.ingest.vision_ocr import page_image, region_image
from docuai.llm.client import LlmClient
from docuai.llm.interface import ImagePart, LlmCompletion, LlmRequest, TextPart, Usage

ANSWER = {
    "readings": [
        {"id": "v1", "page_shows": "1 655"},
        {"id": "v2", "page_shows": None},
        {"id": "v9", "page_shows": "x"},
    ]
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage())


def page(number: int, source: str) -> Page:
    return Page(
        page_id=f"cmr:p{number}", file_id="file-cmr", number=number, width=1000, height=1400,
        text_source=source, needs_ocr=False,
    )  # fmt: skip


def document(*pages: Page) -> DocumentPages:
    return DocumentPages(
        document_id="cmr", doc_type="cmr", file_id="file-cmr", file_sha256="a" * 64, pages=pages
    )


def test_only_listed_values_from_read_pages_get_a_second_look() -> None:
    values = [
        obs("cmr", "header.gross_mass_kg", "1 355", page=1),
        obs("cmr", "header.packages_count", "33", page=2),  # a text-layer page: exact already
        obs("cmr", "document.consignee", "ACME", page=1),
        obs("cmr", "header.country_of_dispatch", "TR", page=1),  # not listed for CMRs
        obs("cmr", "row.gross_mass_kg", "10", page=1, row_number=1),  # rows are not looked at
    ]
    chosen = values_to_check(document(page(1, "ocr"), page(2, "native")), values)
    assert [v.field_key for v in chosen] == ["header.gross_mass_kg", "document.consignee"]
    assert pages_of(chosen) == (1,)


async def test_the_model_reads_blind_and_every_reading_is_kept(tmp_path: Path) -> None:
    values = values_to_check(
        document(page(1, "ocr")),
        [
            obs("cmr", "header.gross_mass_kg", "1 355"),
            obs("cmr", "document.consignee", "SECRET-FIRST-READING"),
        ],
    )
    provider = Scripted()
    client = LlmClient(provider, FileRecorder(tmp_path), RecordingMode.LIVE)
    image = await page_image(png_bytes(), "image/png", 1)
    zoom = await region_image(png_bytes(), "image/png", 1, ((0.1, 0.1), (0.3, 0.1), (0.3, 0.12)))
    assert zoom is not None
    result = await second_look(document(page(1, "ocr")), values, [image], [zoom, None], client, "m")
    sent = provider.requests[0].user
    assert [type(part) for part in sent] == [ImagePart, TextPart, ImagePart, TextPart]
    text = "".join(part.text for part in sent if isinstance(part, TextPart))
    assert "SECRET-FIRST-READING" not in text
    assert "1 355" not in text
    assert "v1. the total gross weight of the shipment (zoomed view above)" in text
    (kept,) = result.observations
    assert kept.field_key == "header.gross_mass_kg.second_reading"
    assert kept.raw_value == "1 655"
    assert kept.source == values[0].source
    assert result.problems == ("second look: unknown field id 'v9'",)


async def test_a_line_without_a_box_gets_no_zoomed_view() -> None:
    assert await region_image(png_bytes(), "image/png", 1, ()) is None
