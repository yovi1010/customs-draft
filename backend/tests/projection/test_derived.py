"""Step 6: invoice-level deductions lower the item prices of the invoice's lines."""

from decimal import Decimal

from builders import doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.derived import DEDUCTION_RULE, allocate
from docuai.draft.model import ChosenBy, DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")
ROWS = (
    obs("inv", "header.invoice_total", "1.900,00"),
    obs("inv", "row.description", "Ball valve", row_number=1),
    obs("inv", "row.amount", "1.200,00", row_number=1),
    obs("inv", "row.description", "Gate valve", row_number=2),
    obs("inv", "row.amount", "800,00", row_number=2),
)
CREDIT = obs("inv", "adjustment.deduction", "100,00", row_number=9)


def run(observations: tuple[Observation, ...], commands: tuple[Command, ...] = ()) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV,),
            observations=observations,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_a_deduction_is_allocated_by_amount_and_marked_derived() -> None:
    state = run((*ROWS, CREDIT))
    first, second = (line.fields["amount"] for line in state.draft.lines)
    assert (first.value, second.value) == (Decimal("1140.00"), Decimal("760.00"))
    assert first.status is FieldStatus.CHECK
    assert (first.decision.chosen_by, first.decision.rule) == (ChosenBy.DERIVED, DEDUCTION_RULE)
    assert first.decision.candidates[0].value == Decimal("1200.00")  # the printed amount
    assert not [f for f in state.findings if f.rule_id == "VAL-01"]  # 1140 + 760 = 1900


def test_without_a_deduction_the_printed_amount_stays() -> None:
    first = run(ROWS).draft.lines[0].fields["amount"]
    assert (first.value, first.decision.chosen_by) == (Decimal("1200.00"), ChosenBy.RULE)


def test_a_user_edit_overrides_the_derived_price() -> None:
    target = f"lines[{row('inv', 1)}].amount"
    state = run((*ROWS, CREDIT), (set_value("c1", target, "1150", before="1140.00"),))
    first, second = (line.fields["amount"] for line in state.draft.lines)
    assert (first.value, first.status) == (Decimal("1150"), FieldStatus.EDITED)
    assert second.value == Decimal("760.00")


def test_shares_are_rounded_to_the_cent_and_add_up() -> None:
    shares = allocate(Decimal("100"), [Decimal(1), Decimal(1), Decimal(1)])
    assert shares == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
