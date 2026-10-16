"""Ingest on PDFs and images generated in the test (no real documents needed)."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest
from pdf_fixtures import encrypted_pdf, png_bytes, scanned_pdf, text_pdf

from docuai.ingest.pdf import UnreadableFileError, render_page_png, sniff_media_type
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage

INVOICE_LINES = [
    "COMMERCIAL INVOICE No 2024-118",
    "Seller ACME Valves Ltd Izmir Turkey",
    "Ball valve DN50 240 PCS 18.240,00 EUR",
    "Gate valve DN80 120 PCS 30.080,00 EUR",
    "Total gross weight 1.226,00 kg",
    "Total 48.320,00 EUR",
]


def stored_file_count(root: Path) -> int:
    return len([p for p in root.rglob("*") if p.is_file()])


@pytest.fixture
def storage(tmp_path: Path) -> LocalDiskStorage:
    return LocalDiskStorage(tmp_path / "files")


async def test_native_pdf_gives_layout_lines_with_geometry(storage: LocalDiskStorage) -> None:
    ingested = await ingest_file(text_pdf(INVOICE_LINES), "invoice.pdf", storage)
    page = ingested.pages[0]
    assert ingested.file.media_type == "application/pdf"
    assert (page.text_source, page.needs_ocr) == ("native", False)
    assert [line.text for line in page.lines] == INVOICE_LINES
    total = page.lines[4]
    assert total.line_id == f"{ingested.file.sha256}:1:L5"
    assert [token.text for token in total.tokens][-2:] == ["1.226,00", "kg"]
    for x, y in total.polygon:
        assert 0.0 <= x <= 1.0
        assert 0.0 <= y <= 1.0
    assert total.polygon[0][0] == pytest.approx(72 / 595, abs=0.01)
    assert page.width == Decimal("595.0")


async def test_rotation_is_recorded_and_geometry_stays_unrotated(storage: LocalDiskStorage) -> None:
    upright = await ingest_file(text_pdf(INVOICE_LINES), "a.pdf", storage)
    turned = await ingest_file(text_pdf(INVOICE_LINES, rotation=90), "b.pdf", storage)
    assert turned.pages[0].rotation == 90
    # Reading order may change with rotation; each line keeps its unrotated position.
    turned_by_text = {line.text: line.polygon for line in turned.pages[0].lines}
    assert sorted(turned_by_text) == sorted(INVOICE_LINES)
    for line in upright.pages[0].lines:
        assert turned_by_text[line.text] == line.polygon


async def test_scans_and_thin_text_layers_need_ocr(storage: LocalDiskStorage) -> None:
    scan = await ingest_file(scanned_pdf(), "scan.pdf", storage)
    stamp_only = await ingest_file(text_pdf(["ORIGINAL"]), "stamp.pdf", storage)
    for ingested in (scan, stamp_only):
        page = ingested.pages[0]
        assert (page.text_source, page.needs_ocr, page.lines) == ("ocr", True, ())
        assert ingested.pages_needing_ocr == (1,)


async def test_images_are_one_page_that_needs_ocr(storage: LocalDiskStorage) -> None:
    ingested = await ingest_file(png_bytes(300, 200), "cmr.jpg.png", storage)
    page = ingested.pages[0]
    assert ingested.file.media_type == "image/png"
    assert (page.number, page.needs_ocr) == (1, True)
    assert (page.width, page.height) == (Decimal(300), Decimal(200))


async def test_same_bytes_give_the_same_ids_and_one_stored_copy(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path)
    data = text_pdf(INVOICE_LINES)
    first = await ingest_file(data, "invoice.pdf", storage)
    again = await ingest_file(data, "renamed.pdf", storage)
    assert first.pages == again.pages
    assert first.file.storage_key == again.file.storage_key
    assert await storage.get(first.file.storage_key) == data
    assert stored_file_count(tmp_path) == 1


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7 truncated garbage"])
async def test_unreadable_files_raise(storage: LocalDiskStorage, data: bytes) -> None:
    with pytest.raises(UnreadableFileError):
        await ingest_file(data, "broken.pdf", storage)


async def test_password_protected_pdf_is_unreadable(storage: LocalDiskStorage) -> None:
    data = encrypted_pdf()
    with pytest.raises(UnreadableFileError, match="password"):
        await ingest_file(data, "locked.pdf", storage)


def test_media_type_comes_from_content_not_the_name() -> None:
    assert sniff_media_type(png_bytes()) == "image/png"
    assert sniff_media_type(text_pdf(["x"])) == "application/pdf"
    assert sniff_media_type(b"GIF89a") is None


def test_pages_render_to_png() -> None:
    assert render_page_png(text_pdf(INVOICE_LINES), "application/pdf", 1, dpi=72)[:8] == (
        b"\x89PNG\r\n\x1a\n"
    )


@pytest.mark.parametrize("key", ["../../etc/passwd", "/etc/passwd", r"sha256\..\..\x", "C:/x", ""])
async def test_storage_keys_cannot_escape_the_root(storage: LocalDiskStorage, key: str) -> None:
    with pytest.raises(ValueError, match="escapes"):
        await storage.get(key)


async def test_corrupt_image_is_unreadable_not_a_crash(storage: LocalDiskStorage) -> None:
    corrupt_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    with pytest.raises(UnreadableFileError):
        await ingest_file(corrupt_png, "scan.png", storage)


async def test_files_can_be_ingested_in_parallel(storage: LocalDiskStorage) -> None:
    # PDFium is not thread-safe; the pipeline ingests a packet's files concurrently.
    files = [text_pdf([f"{line} {n}" for line in INVOICE_LINES]) for n in range(24)]
    results = await asyncio.gather(
        *(ingest_file(data, f"{n}.pdf", storage) for n, data in enumerate(files))
    )
    assert all(not result.pages[0].needs_ocr for result in results)
