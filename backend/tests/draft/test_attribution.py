"""Error attribution (ARCHITECTURE.md §10.2): one test per category, from stored data only."""

from decimal import Decimal

from builders import T0, choose, clear, doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.attribution import (
    Attribution,
    AttributionInputs,
    ErrorCategory,
    FoundIn,
    attribute,
)
from docuai.draft.commands import Command, Revert
from docuai.draft.documents import DocumentInfo
from docuai.draft.hs import HsSuggestion, SuggestedCode
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.facts.layout import LayoutLine, Page, TextSource
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL, CMR = doc("inv", "commercial_invoice"), doc("pl", "packing_list"), doc("cmr", "cmr")
DOCS = (INV, PL, CMR)
GROSS = "header.gross_mass_kg"


def page(document_id: str, *texts: str, source: TextSource = "ocr") -> Page:
    page_id = f"{document_id}:p1"
    return Page(
        page_id=page_id, file_id=f"file-{document_id}", number=1, width=Decimal(595),
        height=Decimal(842), text_source=source, needs_ocr=source == "ocr",
        lines=tuple(
            LayoutLine(line_id=f"{page_id}:L{n}", page_id=page_id, text=text, polygon=())
            for n, text in enumerate(texts, start=1)
        ),
    )  # fmt: skip


def line(document_id: str, n: int) -> str:
    return f"{document_id}:p1:L{n}"


def attributions(
    observations: list[Observation],
    commands: list[Command],
    pages: list[Page],
    *,
    documents: tuple[DocumentInfo, ...] = DOCS,
    suggestions: tuple[HsSuggestion, ...] = (),
) -> tuple[Attribution, ...]:
    state = project(
        ProjectionInputs(
            documents=documents, observations=tuple(observations), commands=tuple(commands),
            precedence=load_precedence(), tolerances=load_tolerances(), template=load_template(),
            hs_suggestions=suggestions,
        )
    )  # fmt: skip
    return attribute(
        AttributionInputs(
            state=state, observations=tuple(observations), documents=documents, pages=tuple(pages)
        )
    )


def only(found: tuple[Attribution, ...]) -> Attribution:
    assert len(found) == 1, found
    return found[0]


def gross(document_id: str, raw: str, n: int = 1, version: str = "v1") -> Observation:
    return obs(document_id, GROSS, raw, line_ids=(line(document_id, n),), extractor_version=version)


def test_a_document_had_the_right_value_but_precedence_chose_another() -> None:
    pages = [page("pl", "Gross 1.226,00 kg"), page("cmr", "Gross weight 1.240,00 kg")]
    observations = [gross("pl", "1.226,00"), gross("cmr", "1.240,00")]

    typed = only(attributions(observations, [set_value("c1", GROSS, "1240", "1226")], pages))
    chosen = only(
        attributions(
            observations, [choose("c1", GROSS, observations[1].observation_id, "1226")], pages
        )
    )

    for found in (typed, chosen):
        assert found.category is ErrorCategory.PRECEDENCE
        assert found.found_in is FoundIn.CANDIDATE
        assert found.line_ids == (line("cmr", 1),)
        assert found.rule == "precedence:packing_list"
        assert found.machine_value == "1226.00"
        assert Decimal(found.corrected_value) == Decimal(1240)


def test_corrected_value_in_the_cited_line_is_an_extraction_error() -> None:
    pages = [page("pl", "Gross 1.226,00 kg  Net 1.100,00 kg")]
    found = only(
        attributions([gross("pl", "1.100,00")], [set_value("c1", GROSS, "1226", "1100")], pages)
    )
    assert (found.category, found.found_in) == (ErrorCategory.EXTRACTION, FoundIn.CITED)
    assert found.line_ids == (line("pl", 1),)


def test_corrected_value_on_a_nearby_line_is_an_extraction_error() -> None:
    pages = [page("pl", "Net weight 1.100,00 kg", "Gross weight 1 226,00 kg")]
    found = only(
        attributions([gross("pl", "1.100,00")], [set_value("c1", GROSS, "1226", "1100")], pages)
    )
    assert (found.category, found.found_in) == (ErrorCategory.EXTRACTION, FoundIn.NEARBY)
    assert found.line_ids == (line("pl", 2),)


def test_a_missed_value_printed_elsewhere_is_an_extraction_error() -> None:
    far = ["Item"] * 10
    pages = [page("inv", "Invoice 12/2026", *far, "Total EUR 48.320,00")]
    found = only(
        attributions([], [set_value("c1", "header.invoice_total", "48320.00", None)], pages)
    )
    assert (found.category, found.found_in) == (ErrorCategory.EXTRACTION, FoundIn.ELSEWHERE)
    assert found.machine_value is None
    assert found.line_ids == (line("inv", 12),)


def test_cited_line_without_the_extracted_value_is_a_hallucination() -> None:
    pages = [page("inv", "Valve DN50  10 PCE  125,00")]
    amount = obs(
        "inv", "row.amount", "1.000,00", row_number=1, line_ids=(line("inv", 1),),
        extractor_version="v7",
    )  # fmt: skip
    description = obs("inv", "row.description", "Valve DN50", row_number=1)
    target = f"lines[{row('inv', 1)}].amount"

    found = only(
        attributions([description, amount], [set_value("c1", target, "1250", "1000")], pages)
    )

    assert (found.category, found.found_in) == (ErrorCategory.HALLUCINATION, FoundIn.NOWHERE)
    assert found.extractor_version == "v7"
    assert found.field == "amount"


def test_a_value_in_no_ocr_text_but_read_from_an_ocr_page_is_possibly_ocr() -> None:
    pages = [page("pl", "Gross weight 1.226,00 kg", source="ocr")]
    found = only(
        attributions([gross("pl", "1.226,00")], [set_value("c1", GROSS, "1228", "1226")], pages)
    )
    assert (found.category, found.found_in) == (ErrorCategory.POSSIBLY_OCR, FoundIn.NOWHERE)


def test_a_value_in_no_document_is_missing_data() -> None:
    native = [page("pl", "Gross weight 1.226,00 kg", source="native")]
    read = only(
        attributions([gross("pl", "1.226,00")], [set_value("c1", GROSS, "1228", "1226")], native)
    )
    unread = only(
        attributions([], [set_value("c1", "header.importer_eori", "BG1234", None)], native)
    )

    assert read.category is ErrorCategory.MISSING_DATA  # the text layer is exact: not OCR
    assert (unread.category, unread.found_in) == (ErrorCategory.MISSING_DATA, FoundIn.NOWHERE)


def test_a_corrected_hs_suggestion_is_the_suggesters_error() -> None:
    line_key = row("inv", 1)
    observations = [obs("inv", "row.description", "Perlite filter aid", row_number=1)]
    suggestion = HsSuggestion(
        line_key=line_key, suggester_version="hs-v1",
        codes=(SuggestedCode(code="2530100000", description="Perlite", reasoning="",
                             sources=(), support=0),),
    )  # fmt: skip
    target = f"lines[{line_key}].commodity_code"
    found = only(
        attributions(
            observations, [set_value("c1", target, "6806200000", "2530100000")],
            [page("inv", "Perlite filter aid")], suggestions=(suggestion,),
        )
    )  # fmt: skip
    assert found.category is ErrorCategory.SUGGESTION
    assert found.rule == "suggestion:hs"
    assert found.extractor_version == "v1"  # of the line's row, for the per-version counts


def test_a_corrected_rule_value_is_a_rule_error() -> None:
    found = only(
        attributions(
            [], [set_value("c1", "header.declaration_type", "EX", "IM")], [page("inv", "")]
        )
    )
    assert found.category is ErrorCategory.PRECEDENCE
    assert (found.rule or "").startswith("template:")


def test_confirmations_clears_and_reverted_edits_are_not_corrections() -> None:
    pages = [page("pl", "Gross 1.226,00 kg")]
    observations = [gross("pl", "1.226,00")]
    undone = Revert(
        command_id="c3", packet_id="pkt-1", actor="usr-1", created_at=T0, target=GROSS,
        reverted_command_id="c2",
    )  # fmt: skip
    commands: list[Command] = [
        set_value("c1", "header.invoice_currency", "EUR", None),
        set_value("c2", GROSS, "999", "1226"),
        undone,
    ]
    found = attributions(
        [*observations, obs("inv", "header.invoice_currency", "EUR")], commands, pages
    )
    assert found == ()
    assert attributions(observations, [clear("c1", GROSS, "1226")], pages) == ()
