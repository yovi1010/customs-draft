"""Ingest on PDFs and images generated in the test (no real documents needed)."""

from decimal import Decimal
from pathlib import Path

import pymupdf
import pytest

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


def text_pdf(lines: list[str], rotation: int = 0) -> bytes:
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    for index, line in enumerate(lines):
        page.insert_text((72, 100 + 24 * index), line, fontsize=11)
    page.set_rotation(rotation)
    return bytes(document.tobytes())


def png_bytes(width: int = 300, height: int = 200) -> bytes:
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pixmap.clear_with(255)
    return bytes(pixmap.tobytes("png"))


def scanned_pdf() -> bytes:
    """A page that is only an image, like a scan without OCR."""
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png_bytes(1240, 1754))
    return bytes(document.tobytes())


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
    assert turned.pages[0].lines[0].polygon == upright.pages[0].lines[0].polygon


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
    document = pymupdf.open()
    document.new_page()
    data = document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="o")
    with pytest.raises(UnreadableFileError, match="password"):
        await ingest_file(bytes(data), "locked.pdf", storage)


def test_media_type_comes_from_content_not_the_name() -> None:
    assert sniff_media_type(png_bytes()) == "image/png"
    assert sniff_media_type(text_pdf(["x"])) == "application/pdf"
    assert sniff_media_type(b"GIF89a") is None


def test_pages_render_to_png() -> None:
    assert render_page_png(text_pdf(INVOICE_LINES), "application/pdf", 1, dpi=72)[:8] == (
        b"\x89PNG\r\n\x1a\n"
    )


async def test_storage_keys_cannot_escape_the_root(storage: LocalDiskStorage) -> None:
    with pytest.raises(ValueError, match="escapes"):
        await storage.get("../../etc/passwd")


async def test_corrupt_image_is_unreadable_not_a_crash(storage: LocalDiskStorage) -> None:
    corrupt_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    with pytest.raises(UnreadableFileError):
        await ingest_file(corrupt_png, "scan.png", storage)
