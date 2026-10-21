from decimal import Decimal

import pytest

from docuai.extract.citations import UNVERIFIED_CONFIDENCE, cite, find_span
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.facts.layout import LayoutLine, Page, Token

SHA = "a" * 64


def box(x0: float, x1: float, y0: float = 0.1, y1: float = 0.12) -> tuple[tuple[float, float], ...]:
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def native_line(page_id: str, n: int, words: list[tuple[str, float, float]]) -> LayoutLine:
    line_id = f"{page_id}:L{n}"
    tokens = tuple(
        Token(token_id=f"{line_id}:w{i}", text=text, polygon=box(x0, x1))
        for i, (text, x0, x1) in enumerate(words, start=1)
    )
    return LayoutLine(
        line_id=line_id,
        page_id=page_id,
        text=" ".join(text for text, _, _ in words),
        polygon=box(words[0][1], words[-1][2]),
        tokens=tokens,
    )


def document() -> DocumentPages:
    page_id = f"{SHA}:3"
    lines = (
        native_line(page_id, 1, [("COMMERCIAL", 0.1, 0.3), ("INVOICE", 0.31, 0.45)]),
        native_line(page_id, 2, [("Total", 0.1, 0.18), ("gross", 0.19, 0.27),
                                 ("weight", 0.28, 0.38), ("1.226,00", 0.6, 0.7),
                                 ("kg", 0.71, 0.74)]),
        LayoutLine(line_id=f"{page_id}:L3", page_id=page_id, text="Ball  valve DN50",
                   polygon=box(0.1, 0.5), confidence=Decimal("0.71")),
    )  # fmt: skip
    page = Page(
        page_id=page_id, file_id="f", number=3, width=Decimal(595), height=Decimal(842),
        text_source="native", needs_ocr=False, lines=lines,
    )  # fmt: skip
    return DocumentPages(
        document_id=f"{SHA}:3-3", doc_type="commercial_invoice", file_id="f", file_sha256=SHA,
        pages=(page,),
    )  # fmt: skip


def test_evidence_uses_short_ids_per_document_page() -> None:
    evidence = build_evidence(document())
    assert evidence.text.splitlines()[:3] == [
        "--- page 1 ---",
        "[p1L1] COMMERCIAL INVOICE",
        "[p1L2] Total gross weight 1.226,00 kg",
    ]
    assert evidence.lines["p1L2"].line_id == f"{SHA}:3:L2"
    assert evidence.page_numbers["p1L2"] == 3


@pytest.mark.parametrize(
    ("text", "value", "span"),
    [
        ("Total gross weight 1.226,00 kg", "1.226,00", (19, 27)),
        ("Ball  valve DN50", "ball valve", (0, 11)),
        ("Total 48.320,00 EUR", "48.320,00 eur", (6, 19)),
        ("Total 48.320,00 EUR", "48320.00", None),
        ("anything", "  ", None),
    ],
)
def test_find_span_ignores_case_and_whitespace_only(
    text: str, value: str, span: tuple[int, int] | None
) -> None:
    assert find_span(text, value) == span


def test_verified_citation_covers_only_the_cited_words() -> None:
    citation = cite(build_evidence(document()), "p1L2", "1.226,00 kg")
    assert citation is not None
    assert citation.verified
    assert citation.page_number == 3
    assert citation.polygon == box(0.6, 0.74)
    assert citation.confidence == Decimal("0.95")


def test_unverified_citation_is_kept_with_low_confidence() -> None:
    citation = cite(build_evidence(document()), "p1L2", "1.262,00")
    assert citation is not None
    assert not citation.verified
    assert citation.polygon == box(0.1, 0.74)  # the whole line
    assert citation.confidence == UNVERIFIED_CONFIDENCE


def test_ocr_confidence_caps_the_citation_and_unknown_lines_are_rejected() -> None:
    evidence = build_evidence(document())
    ocr_citation = cite(evidence, "p1L3", "Ball valve")
    assert ocr_citation is not None
    assert ocr_citation.confidence == Decimal("0.71")
    assert ocr_citation.polygon == box(0.1, 0.5)  # no word geometry: the line box
    assert cite(evidence, "p9L99", "anything") is None


@pytest.mark.parametrize(
    ("text", "value", "span"),
    [
        ("Hauptstraße 59A", "59A", (12, 15)),  # ß folds to "ss": two characters from one
        ("Hauptstraße 59A", "straße", (5, 11)),
        ("İZMİR 35000", "35000", (6, 11)),  # dotted capital I folds to i + combining dot
        ("Total ½ kg", "kg", (8, 10)),
    ],
)
def test_find_span_survives_case_folding_that_changes_length(
    text: str, value: str, span: tuple[int, int]
) -> None:
    assert find_span(text, value) == span


@pytest.mark.parametrize(
    ("text", "value", "span"),
    [
        # A number is only found whole: not inside a longer number.
        ("Total gross weight 22440 KG", "2244", None),
        ("Total gross weight 22440 KG", "440", None),
        ("Invoice No 2024-0017 Date 12.03.2024", "17", None),
        ("Amount 1250.00", "250.00", None),
        ("Qty 240 PCS 18.240,00 EUR", "18", None),
        ("HS 3904100080", "39041000", None),
        ("Total gross weight 22440KG", "22440", (19, 24)),  # a unit glued to the number
        ("Net 1.226,00 kg Gross 1.300,00 kg", "1.300,00", (22, 30)),
        ("18 pallets, 18.240,00 EUR", "18", (0, 2)),  # the whole number later in the line
        ("VAT 20%", "20", (4, 6)),
        # A short code is only found as a whole word.
        ("Country of origin: TURKEY", "TUR", None),
        ("INVOICE No 12", "IN", None),
        ("Origin: IN", "IN", (8, 10)),
        ("Total EUR 500", "EUR", (6, 9)),
    ],
)
def test_short_and_numeric_values_match_only_whole(
    text: str, value: str, span: tuple[int, int] | None
) -> None:
    assert find_span(text, value) == span
