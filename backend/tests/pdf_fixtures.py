"""Generated test documents (reportlab + Pillow): no real documents in unit tests."""

import io

import pypdfium2 as pdfium
from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

A4 = (595.0, 842.0)


def text_pdf(
    *pages: list[str], rotation: int = 0, top: float = 100, step: float = 24, size: float = 11
) -> bytes:
    """One page per list of lines; line n's baseline sits ``top + step * n`` points from the top."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for lines in pages or ([],):
        pdf.setFont("Helvetica", size)
        for index, line in enumerate(lines):
            pdf.drawString(72, A4[1] - (top + step * index), line)
        pdf.showPage()
    pdf.save()
    return _rotate(buffer.getvalue(), rotation) if rotation else buffer.getvalue()


def _rotate(data: bytes, rotation: int) -> bytes:
    """Set /Rotate without touching the MediaBox (reportlab's setPageRotation swaps it)."""
    document = pdfium.PdfDocument(data)
    for index in range(len(document)):
        document[index].set_rotation(rotation)
    out = io.BytesIO()
    document.save(out)
    document.close()
    return out.getvalue()


def blank_pdf(pages: int = 1) -> bytes:
    return text_pdf(*([[]] * pages))


def png_bytes(width: int = 300, height: int = 200) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def scanned_pdf() -> bytes:
    """A page that is only an image, like a scan without a text layer."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.drawImage(ImageReader(io.BytesIO(png_bytes(1240, 1754))), 0, 0, *A4)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def encrypted_pdf(user_password: str = "secret") -> bytes:
    buffer = io.BytesIO()
    encryption = StandardEncryption(user_password, ownerPassword="owner", strength=128)
    pdf = canvas.Canvas(buffer, pagesize=A4, encrypt=encryption)
    pdf.drawString(72, 700, "confidential")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
