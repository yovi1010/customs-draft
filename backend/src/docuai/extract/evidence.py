"""The document as the model sees it: layout lines with short ids (ARCHITECTURE.md §10).

    [p1L12] Total gross weight 1.226,00 kg

Short ids (``p<page>L<line>``) keep prompts small; they map back to the full layout
line ids, and through them to page and polygon. The document text is marked as
untrusted data in the prompt: it is never instructions.
"""

from pydantic import BaseModel, ConfigDict

from docuai.facts.layout import LayoutLine, Page


class DocumentPages(BaseModel):
    """One logical document: a page range of one file, after segmentation."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    doc_type: str
    file_id: str
    file_sha256: str
    pages: tuple[Page, ...]


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    lines: dict[str, LayoutLine]  # short id -> line
    page_numbers: dict[str, int]  # short id -> page number within the file


def build_evidence(document: DocumentPages) -> Evidence:
    rendered: list[str] = []
    lines: dict[str, LayoutLine] = {}
    page_numbers: dict[str, int] = {}
    for position, page in enumerate(document.pages, start=1):
        rendered.append(f"--- page {position} ---")
        for index, line in enumerate(page.lines, start=1):
            short = f"p{position}L{index}"
            lines[short] = line
            page_numbers[short] = page.number
            rendered.append(f"[{short}] {line.text}")
    return Evidence(text="\n".join(rendered), lines=lines, page_numbers=page_numbers)
