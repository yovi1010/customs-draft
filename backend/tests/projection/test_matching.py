"""Step 3 matching and the step 6 totals it enables (hand-written facts)."""

from decimal import Decimal

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.derived import LINES_RULE, SUM_RULE
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import ChosenBy, DraftState, FieldStatus, GoodsLine
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL, PL2 = (
    doc("inv", "commercial_invoice"),
    doc("pl", "packing_list"),
    doc("pl2", "packing_list"),
)


def line(doc_id: str, n: int, description: str, net: str, gross: str | None = None,
         packages: str | None = None) -> tuple[Observation, ...]:  # fmt: skip
    found = [
        obs(doc_id, "row.description", description, row_number=n),
        obs(doc_id, "row.net_mass_kg", net, row_number=n, normalized=net),
    ]
    if gross is not None:
        found.append(obs(doc_id, "row.gross_mass_kg", gross, row_number=n, normalized=gross))
    if packages is not None:
        found.append(obs(doc_id, "row.packages_count", packages, row_number=n))
    return tuple(found)


INVOICE = (
    *line("inv", 1, "Expandable Polystyrene BF395", "3200"),
    *line("inv", 2, "Expandable Polystyrene BF395M", "12800"),
)
PACKING = (
    *line("pl", 1, "STYROPEK BF 395 (800kg SS)", "3200", "3252", "4"),
    *line("pl", 2, "STYROPEK BF 395M (800kg SS)", "8000", "8130", "10"),
    *line("pl", 3, "STYROPEK BF 395M (800kg SS)", "4800", "4878", "6"),
    obs("pl", "row.description", "ON 17 PALLETS", row_number=4),
    obs("pl", "row.packages_count", "17", row_number=4),
)


def run(
    observations: tuple[Observation, ...], documents: tuple[DocumentInfo, ...] = (INV, PL)
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=documents,
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def values(goods: GoodsLine, *names: str) -> tuple[object, ...]:
    return tuple(goods.fields[name].value for name in names)


def test_packing_list_rows_reach_the_invoice_line_they_describe() -> None:
    first, second = run((*INVOICE, *PACKING)).draft.lines
    assert values(first, "gross_mass_kg", "packages_count") == (Decimal(3252), Decimal(4))
    # Two lots of BF395M on one invoice row: summed by code.
    assert values(second, "gross_mass_kg", "packages_count") == (Decimal(13008), Decimal(16))
    assert second.fields["gross_mass_kg"].decision.candidates[0].evidence is None


def test_a_row_that_resembles_no_line_stays_unmatched() -> None:
    lines = run((*INVOICE, *PACKING)).draft.lines
    assert all(goods.fields["packages_count"].value != Decimal(17) for goods in lines)


def test_partial_documents_are_summed_for_the_shipment_totals() -> None:
    per_container = (
        obs("pl", "header.gross_mass_kg", "16260", normalized="16260"),
        obs("pl2", "header.gross_mass_kg", "16260", normalized="16260"),
        obs("pl", "header.packages_count", "20"),
        obs("pl2", "header.packages_count", "20"),
    )
    invoice = (
        *line("inv", 1, "Expandable Polystyrene BF295", "16000"),
        *line("inv", 2, "Expandable Polystyrene BF395M", "16000"),
    )
    state = run((*invoice, *per_container), (INV, PL, PL2))
    gross = state.draft.header["gross_mass_kg"]
    assert (gross.value, gross.status, gross.decision.rule) == (
        Decimal(32520), FieldStatus.CHECK, SUM_RULE,
    )  # fmt: skip
    assert state.draft.header["packages_count"].value == Decimal(40)
    assert not [f for f in state.findings if f.rule_id == "MASS-02"]


def test_a_document_that_covers_the_goods_is_not_summed() -> None:
    copies = (
        obs("pl", "header.gross_mass_kg", "32520", normalized="32520"),
        obs("pl2", "header.gross_mass_kg", "32520", normalized="32520"),
    )
    invoice = (*line("inv", 1, "Granules", "32000"),)
    gross = run((*invoice, *copies), (INV, PL, PL2)).draft.header["gross_mass_kg"]
    assert (gross.value, gross.decision.chosen_by) == (Decimal(32520), ChosenBy.RULE)


def test_a_missing_header_total_is_the_sum_of_the_lines() -> None:
    packages = run((*INVOICE, *PACKING)).draft.header["packages_count"]
    assert (packages.value, packages.decision.rule) == (Decimal(20), LINES_RULE)


PVC_INVOICE = tuple(
    obs("inv", "row.description", f"PVC granules S-70 grade {grade}", row_number=n)
    for n, grade in enumerate("ABC", start=1)
)
PVC_PACKING = (
    *line("pl", 1, "PVC GRANULES S-70 big bags", "10150", "10200", "10"),
    *line("pl", 2, "PVC GRANULES S-70 big bags", "10200", "10250", "10"),
    *line("pl", 3, "PVC GRANULES S-70 big bags", "10150", "10200", "10"),
)


def test_rows_that_resemble_several_lines_equally_stay_unmatched() -> None:
    state = run((*PVC_INVOICE, *PVC_PACKING))
    assert all(not goods.matched_rows for goods in state.draft.lines)
    assert all("net_mass_kg" not in goods.fields or goods.fields["net_mass_kg"].value is None
               for goods in state.draft.lines)  # fmt: skip
    assert len(state.draft.unmatched_rows) == 3
    sides = sorted(f.params["side"] for f in state.findings if f.rule_id == "LINE-01")
    assert sides == ["line", "line", "line", "rows"]


def test_an_equal_net_mass_breaks_a_tie_between_equal_descriptions() -> None:
    invoice = tuple(
        o
        for n, (grade, net) in enumerate((("A", "10150"), ("B", "10200"), ("C", "10100")), 1)
        for o in line("inv", n, f"PVC granules S-70 grade {grade}", net)
    )
    packing = (
        *line("pl", 1, "PVC GRANULES S-70 big bags", "10150", "10200", "10"),
        *line("pl", 2, "PVC GRANULES S-70 big bags", "10200", "10250", "10"),
    )
    first, second, third = run((*invoice, *packing)).draft.lines
    assert first.fields["gross_mass_kg"].value == Decimal(10200)
    assert second.fields["gross_mass_kg"].value == Decimal(10250)
    assert not third.matched_rows


def test_a_total_row_never_joins_a_line() -> None:
    invoice = (*line("inv", 1, "PVC granules S-70", "20000"),)
    packing = (
        *line("pl", 1, "PVC granules S-70 lot 1", "10000", "10050", "10"),
        *line("pl", 2, "PVC granules S-70 lot 2", "10000", "10050", "10"),
        *line("pl", 3, "TOTAL PVC granules S-70", "20000", "20100", "20"),
    )
    state = run((*invoice, *packing))
    (goods,) = state.draft.lines
    assert goods.fields["gross_mass_kg"].value == Decimal(20100)
    assert [r.description for r in state.draft.unmatched_rows] == ["TOTAL PVC granules S-70"]


def test_a_sum_of_more_rows_than_expected_is_marked_check() -> None:
    invoice = (
        obs("inv", "row.description", "Steel flange PN16 DN50", row_number=1),
        obs("inv", "row.description", "Copper pipe 22 mm", row_number=2),
    )
    packing = (
        *line("pl", 1, "Steel flange PN16 DN50 crate 1", "900", "940", "2"),
        *line("pl", 2, "Steel flange PN16 DN50 crate 2", "900", "940", "2"),
    )
    first, _ = run((*invoice, *packing)).draft.lines
    gross = first.fields["gross_mass_kg"]
    assert (gross.value, gross.status) == (Decimal(1880), FieldStatus.CHECK)
    assert first.fields["packages_count"].status is FieldStatus.CHECK


def test_lots_of_one_line_on_a_longer_packing_list_stay_auto() -> None:
    second = run((*INVOICE, *PACKING)).draft.lines[1]
    assert second.fields["gross_mass_kg"].status is FieldStatus.AUTO
