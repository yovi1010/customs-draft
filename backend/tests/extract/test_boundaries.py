"""Grouping pages into documents from constructed page perceptions (no model, no network)."""

from docuai.extract.boundaries import (
    GroupedDocument,
    boundary_cues,
    group_pages,
    load_segment_rules,
)
from docuai.extract.schemas.segment import PagePerception


def page(
    number: int,
    doc_type: str,
    *,
    heading: bool = True,
    certainty: str = "high",
    of: tuple[int, int] | None = None,
    refs: tuple[str, ...] = (),
    issuer: str | None = None,
    continued: bool = False,
) -> PagePerception:
    return PagePerception.model_validate(
        {
            "page": number,
            "doc_type": doc_type,
            "certainty": certainty,
            "heading": heading,
            "page_number": of[0] if of else None,
            "page_total": of[1] if of else None,
            "references": list(refs),
            "issuer": issuer,
            "continued": continued,
        }
    )


def spans(documents: list[GroupedDocument]) -> list[tuple[int, int, str]]:
    return [(d.first_page, d.last_page, d.doc_type) for d in documents]


def test_page_one_of_three_keeps_three_pages_together_then_a_new_document() -> None:
    pages = [
        page(1, "commercial_invoice", of=(1, 3), refs=("INV-7",)),
        page(2, "commercial_invoice", of=(2, 3), refs=("INV-7",)),
        page(3, "commercial_invoice", heading=False, of=(3, 3)),
        page(4, "commercial_invoice", of=(1, 1), refs=("INV-8",)),
    ]
    assert spans(group_pages(pages)) == [(1, 3, "commercial_invoice"), (4, 4, "commercial_invoice")]


def test_page_numbers_outweigh_a_reprinted_heading_and_a_misread_type() -> None:
    pages = [
        page(1, "commercial_invoice", of=(1, 2), issuer="Acme Chemicals Ltd"),
        page(2, "packing_list", certainty="low", of=(2, 2), issuer="ACME CHEMICALS"),
    ]
    (only,) = group_pages(pages)
    assert (only.first_page, only.last_page, only.doc_type) == (1, 2, "commercial_invoice")


def test_two_invoices_back_to_back_split_on_their_own_numbers() -> None:
    pages = [
        page(1, "commercial_invoice", refs=("2024/0117",), issuer="Acme"),
        page(2, "commercial_invoice", refs=("2024/0118",), issuer="Acme"),
    ]
    first, second = group_pages(pages)
    assert (first.last_page, second.first_page) == (1, 2)
    assert "different_references" in second.start_cues


def test_the_same_number_printed_differently_is_one_reference() -> None:
    pages = [
        page(1, "commercial_invoice", refs=("INV 2024-0117",)),
        page(2, "commercial_invoice", refs=("inv2024/0117",)),
    ]
    assert spans(group_pages(pages)) == [(1, 2, "commercial_invoice")]


def test_export_declaration_then_transit_declaration_are_two_documents() -> None:
    pages = [
        page(1, "export_declaration", refs=("24BE000123EX",), issuer="Customs Antwerp"),
        page(2, "transit_declaration", refs=("24BE000456TR",), issuer="Customs Antwerp"),
    ]
    assert spans(group_pages(pages)) == [
        (1, 1, "export_declaration"),
        (2, 2, "transit_declaration"),
    ]


def test_a_continuation_page_without_a_header_stays_with_its_document() -> None:
    pages = [
        page(1, "commercial_invoice", refs=("7",)),
        page(2, "other", heading=False, certainty="low", continued=True),
        page(3, "packing_list"),
    ]
    assert spans(group_pages(pages)) == [(1, 2, "commercial_invoice"), (3, 3, "packing_list")]


def test_terms_on_the_back_of_a_bill_of_lading_stay_with_it() -> None:
    pages = [
        page(1, "bill_of_lading", refs=("MSCU123",)),
        page(2, "other", heading=False, certainty="low"),
        page(3, "bill_of_lading", heading=False),
    ]
    assert spans(group_pages(pages)) == [(1, 3, "bill_of_lading")]


def test_the_document_type_is_voted_with_the_first_page_counting_most() -> None:
    pages = [
        page(1, "other", certainty="low"),
        page(2, "commercial_invoice", heading=False),
        page(3, "commercial_invoice", heading=False),
        page(4, "commercial_invoice", heading=False),
    ]
    (only,) = group_pages(pages)
    assert (only.doc_type, only.certain) == ("commercial_invoice", True)
    tie = group_pages([page(1, "atr", certainty="low"), page(2, "eur1", heading=False)])
    assert [(d.doc_type, d.certain) for d in tie] == [("atr", False)]


def test_a_single_page_and_an_empty_file() -> None:
    assert spans(group_pages([page(1, "cmr")])) == [(1, 1, "cmr")]
    assert group_pages([]) == []


def test_every_cue_the_code_can_name_has_a_weight() -> None:
    rules = load_segment_rules()
    a = page(1, "commercial_invoice", of=(1, 2), refs=("1",), issuer="Acme", continued=True)
    combos = [
        (a, page(2, "commercial_invoice", of=(2, 2), refs=("1",), issuer="Acme", continued=True)),
        (a, page(2, "cmr", heading=False, of=(1, 1), refs=("2",), issuer="Other")),
        (page(1, "cmr", of=(2, 2)), page(2, "atr", of=(5, 9))),
    ]
    named = {cue for before, after in combos for cue in boundary_cues(before, after)}
    assert named == set(rules.cues)
