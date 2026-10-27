"""The same document twice is used once, and the user is told (DOC-06, draft/duplicates.py)."""

from decimal import Decimal

from builders import T0, doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command, SetDocumentType
from docuai.draft.documents import DocumentInfo
from docuai.draft.findings import Severity
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

# Read by the invoice extractor: a type command keeps only its new type's extractor's facts.
INVOICE = "extract_invoice"


def invoice(document_id: str, number: str, date: str, total: str) -> tuple[Observation, ...]:
    return (
        obs(document_id, "document.number", number, extractor=INVOICE),
        obs(document_id, "document.date", date, extractor=INVOICE),
        obs(document_id, "header.invoice_total", total, extractor=INVOICE),
        obs(document_id, "row.description", "PVC granules S-70", row_number=1, extractor=INVOICE),
        obs(document_id, "row.amount", total, row_number=1, extractor=INVOICE),
        obs(document_id, "row.net_mass_kg", "10.000,00", row_number=1, extractor=INVOICE),
    )


def packing_list(
    document_id: str, gross: str, goods: str = "PVC GRANULES S-70"
) -> tuple[Observation, ...]:
    return (
        obs(document_id, "header.gross_mass_kg", gross),
        obs(document_id, "header.packages_count", "10"),
        obs(document_id, "row.description", goods, row_number=1),
        obs(document_id, "row.net_mass_kg", "10.000,00", row_number=1),
        obs(document_id, "row.gross_mass_kg", gross, row_number=1),
    )


def run(
    documents: tuple[DocumentInfo, ...],
    facts: tuple[Observation, ...],
    commands: tuple[Command, ...] = (),
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=documents,
            observations=facts,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def doc06(state: DraftState) -> list[tuple[str, Severity, str]]:
    return [
        (f.targets[0], f.severity, f.params.get("kind", ""))
        for f in state.findings
        if f.rule_id == "DOC-06"
    ]


def test_the_same_invoice_twice_gives_its_lines_once() -> None:
    state = run(
        (doc("a", "commercial_invoice"), doc("b", "commercial_invoice")),
        (*invoice("a", "INV-7", "01.03.2024", "5.000,00"),
         *invoice("b", "INV 7", "01.03.2024", "5.000,00")),
    )  # fmt: skip
    assert [d.duplicate_of for d in state.documents] == [None, "a"]
    assert len(state.draft.lines) == 1
    assert state.draft.lines[0].fields["amount"].value == Decimal("5000.00")
    assert doc06(state) == [("documents[b]", Severity.DECISION, "duplicate")]


def test_a_packing_list_scanned_twice_is_not_summed() -> None:
    state = run(
        (doc("inv", "commercial_invoice"), doc("p1", "packing_list"), doc("p2", "packing_list")),
        (*invoice("inv", "INV-7", "01.03.2024", "5.000,00"),
         *packing_list("p1", "10.400,00"), *packing_list("p2", "10.400,00")),
    )  # fmt: skip
    assert [d.duplicate_of for d in state.documents] == [None, None, "p1"]
    line = state.draft.lines[0]
    assert line.fields["gross_mass_kg"].value == Decimal("10400.00")
    assert line.fields["net_mass_kg"].value == Decimal("10000.00")
    assert doc06(state) == [("documents[p2]", Severity.DECISION, "duplicate")]


def test_two_packing_lists_with_different_totals_are_both_used() -> None:
    state = run(
        (doc("inv", "commercial_invoice"), doc("p1", "packing_list"), doc("p2", "packing_list")),
        (*invoice("inv", "INV-7", "01.03.2024", "5.000,00"),
         *packing_list("p1", "10.400,00"), *packing_list("p2", "10.500,00")),
    )  # fmt: skip
    assert all(d.duplicate_of is None for d in state.documents)
    assert state.draft.lines[0].fields["gross_mass_kg"].value == Decimal("20900.00")
    assert doc06(state) == []


def test_two_containers_with_equal_totals_but_other_goods_are_both_used() -> None:
    """One packing list per container, loaded to the same weight with other grades."""
    state = run(
        (doc("inv", "commercial_invoice"), doc("p1", "packing_list"), doc("p2", "packing_list")),
        (*invoice("inv", "INV-7", "01.03.2024", "5.000,00"),
         *packing_list("p1", "10.400,00"), *packing_list("p2", "10.400,00", "PVC GRANULES S-65")),
    )  # fmt: skip
    assert all(d.duplicate_of is None for d in state.documents)
    assert doc06(state) == []


def test_two_invoices_sharing_a_number_but_not_a_date_are_both_used_and_flagged() -> None:
    state = run(
        (doc("a", "commercial_invoice"), doc("b", "commercial_invoice")),
        (*invoice("a", "INV-7", "01.03.2024", "5.000,00"),
         *invoice("b", "INV-7", "02.04.2024", "6.000,00")),
    )  # fmt: skip
    assert all(d.usable for d in state.documents)
    assert [d.same_number_as for d in state.documents] == [None, "a"]
    assert len(state.draft.lines) == 2
    assert doc06(state) == [("documents[b]", Severity.DECISION, "number")]


def test_a_user_who_sets_the_type_uses_both() -> None:
    command = SetDocumentType(
        command_id="c1", packet_id="pkt-1", actor="usr-1", created_at=T0,
        target="documents[b].type", doc_type="commercial_invoice",
    )  # fmt: skip
    state = run(
        (doc("a", "commercial_invoice"), doc("b", "commercial_invoice")),
        (*invoice("a", "INV-7", "01.03.2024", "5.000,00"),
         *invoice("b", "INV-7", "01.03.2024", "5.000,00")),
        (command,),
    )  # fmt: skip
    assert all(d.duplicate_of is None for d in state.documents)
    assert len(state.draft.lines) == 2
    assert doc06(state) == []


def test_the_duplicate_finding_offers_to_use_both() -> None:
    state = run(
        (doc("a", "commercial_invoice"), doc("b", "commercial_invoice")),
        (*invoice("a", "INV-7", "01.03.2024", "5.000,00"),
         *invoice("b", "INV-7", "01.03.2024", "5.000,00")),
    )  # fmt: skip
    finding = next(f for f in state.findings if f.rule_id == "DOC-06")
    use_both = finding.actions[0]
    assert use_both.kind == "SetDocumentType"
    assert use_both.target == "documents[b].type"
    assert use_both.payload == {"doc_type": "commercial_invoice"}
