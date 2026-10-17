"""Mistral OCR adapter against a mock transport, plus record/replay and apply_ocr."""

import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from pdf_fixtures import blank_pdf
from pydantic import JsonValue, SecretStr

from docuai.core.recording import FileRecorder, RecordingMissingError, RecordingMode
from docuai.core.retry import ProviderError, RetryPolicy
from docuai.ingest.mistral_ocr import MistralOcr, parse_response
from docuai.ingest.ocr import apply_ocr
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage

FAST = RetryPolicy(call_timeout_s=5, attempts=3, base_delay_s=0.001, max_delay_s=0.002)

RESPONSE: JsonValue = {
    "pages": [
        {
            "index": 0,
            "dimensions": {"width": 1000, "height": 2000, "dpi": 200},
            "markdown": "COMMERCIAL INVOICE No 2024-118 (blocks cover it)",
            "blocks": [
                {
                    "type": "text",
                    "content": "COMMERCIAL INVOICE\nNo 2024-118",
                    "bbox": {"x0": 100, "y0": 100, "x1": 500, "y1": 180},
                    "confidence_scores": {"average_content_confidence_score": 0.9871},
                },
                {
                    "type": "table",
                    "content": "<table><tr><th>Item</th><th>Qty</th></tr>"
                    "<tr><td>Ball valve DN50</td><td>240 PCS</td></tr></table>",
                    "top_left_x": 100, "top_left_y": 400,
                    "bottom_right_x": 900, "bottom_right_y": 480,
                },
            ],
        },
        {
            "index": 1,
            "dimensions": {"width": 1000, "height": 2000},
            "markdown": "Total 48.320,00\n\nEUR",
        },
    ]
}  # fmt: skip


def scan_pdf(pages: int = 2) -> bytes:
    return blank_pdf(pages)


def adapter(
    tmp_path: Path, handler: object, mode: RecordingMode = RecordingMode.LIVE, key: str | None = "k"
) -> MistralOcr:
    return MistralOcr(
        api_key=SecretStr(key) if key else None,
        model="mistral-ocr-latest",
        base_url="https://api.test/v1",
        recorder=FileRecorder(tmp_path / "rec"),
        mode=mode,
        retry=FAST,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )


def test_blocks_become_lines_with_normalised_geometry() -> None:
    first, second = parse_response(RESPONSE)
    assert [line.text for line in first.lines] == [
        "COMMERCIAL INVOICE",
        "No 2024-118",
        "Item | Qty",
        "Ball valve DN50 | 240 PCS",
    ]
    title = first.lines[0]
    assert title.polygon == ((0.1, 0.05), (0.5, 0.05), (0.5, 0.07), (0.1, 0.07))
    assert title.confidence == Decimal("0.987")
    assert first.lines[3].polygon[0] == (0.1, 0.22)
    assert [(line.text, line.polygon) for line in second.lines] == [
        ("Total 48.320,00", ()),
        ("EUR", ()),
    ]


async def test_live_call_sends_only_needed_pages_and_is_recorded(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=RESPONSE)

    result = await adapter(tmp_path, handler).read(
        scan_pdf(), "application/pdf", sha256="a" * 64, pages=(1, 2)
    )
    body = json.loads(seen[0].content)
    assert seen[0].headers["authorization"] == "Bearer k"
    assert body["pages"] == [0, 1]
    assert body["document"]["document_url"].startswith("data:application/pdf;base64,")
    assert result.pages[0].lines[0].text == "COMMERCIAL INVOICE"

    def offline(request: httpx.Request) -> httpx.Response:
        raise AssertionError("replay must not call the provider")

    replayed = await adapter(tmp_path, offline, RecordingMode.REPLAY, key=None).read(
        scan_pdf(), "application/pdf", sha256="a" * 64, pages=(1, 2)
    )
    assert replayed == result


async def test_replay_without_recording_fails_loudly(tmp_path: Path) -> None:
    ocr = adapter(tmp_path, lambda r: httpx.Response(200, json=RESPONSE), RecordingMode.REPLAY)
    with pytest.raises(RecordingMissingError):
        await ocr.read(b"x", "image/png", sha256="b" * 64, pages=(1,))


async def test_missing_key_is_a_clear_error(tmp_path: Path) -> None:
    ocr = adapter(tmp_path, lambda r: httpx.Response(200, json=RESPONSE), key=None)
    with pytest.raises(ProviderError, match="MISTRAL_API_KEY"):
        await ocr.read(b"x", "image/png", sha256="c" * 64, pages=(1,))


async def test_rate_limits_are_retried_and_hard_errors_are_not(tmp_path: Path) -> None:
    replies = iter(
        [httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(200, json=RESPONSE)]
    )
    ok = await adapter(tmp_path / "a", lambda r: next(replies)).read(
        b"x", "image/png", sha256="d" * 64, pages=(1,)
    )
    assert ok.pages
    calls = []

    def bad_request(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(400, json={"message": "bad"})

    with pytest.raises(ProviderError) as error:
        await adapter(tmp_path / "b", bad_request).read(
            b"x", "image/png", sha256="e" * 64, pages=(1,)
        )
    assert error.value.status == 400
    assert len(calls) == 1


def test_parent_timeout_covers_all_retries() -> None:
    policy = RetryPolicy(call_timeout_s=110, attempts=3)
    assert policy.total_timeout_s > 110 * 3


async def test_apply_ocr_fills_scanned_pages_only(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path / "files")
    data = scan_pdf()
    ingested = await ingest_file(data, "scan.pdf", storage)
    ocr = adapter(tmp_path, lambda r: httpx.Response(200, json=RESPONSE))
    filled = await apply_ocr(ingested, data, ocr)
    assert filled.pages_needing_ocr == ()
    first = filled.pages[0]
    assert first.text_source == "ocr"
    assert first.lines[0].line_id == f"{first.page_id}:L1"
    assert first.lines[3].text == "Ball valve DN50 | 240 PCS"


def test_sparse_blocks_fall_back_to_the_markdown_text_and_tables() -> None:
    # A form returned as one table annotation: the blocks hold only the header and footer.
    form = (
        'TUMB\n(253)8682[{"box_2d": [82, 90], "label": "table", "caption": ["'
        "<table><tr><td>3. Country of Origin</td></tr><tr><td>Belgium</td></tr></table>"
        "\nNET WEIGHT 22500 KGS"
    )
    response: JsonValue = {
        "pages": [
            {
                "index": 0,
                "dimensions": {"width": 1000, "height": 2000},
                "markdown": form,
                "blocks": [
                    {"type": "header", "content": "TUMB",
                     "bbox": {"x0": 0, "y0": 0, "x1": 100, "y1": 20}},
                ],
            }
        ]
    }  # fmt: skip
    (page,) = parse_response(response)
    texts = [line.text for line in page.lines]
    assert texts[0] == "TUMB"
    assert texts[-3:] == ["3. Country of Origin", "Belgium", "NET WEIGHT 22500 KGS"]
    assert all(line.polygon == () for line in page.lines)
