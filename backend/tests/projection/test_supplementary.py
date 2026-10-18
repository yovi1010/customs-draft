"""Step 6: supplementary units from the line quantity, SUP-01 when they can't be derived."""

from decimal import Decimal

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.model import ChosenBy, DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import SupplementaryUnit
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

CODE = "8471300000"


def unit(name: str | None) -> SupplementaryUnit:
    return SupplementaryUnit(code=CODE, reference_date="2026-10-15", unit=name, source="test")


def facts(quantity: str, unit_text: str) -> tuple[Observation, ...]:
    return (
        obs("inv", "row.description", "Laptop", row_number=1),
        obs("inv", "row.commodity_code", CODE, row_number=1),
        obs("inv", "row.quantity", quantity, row_number=1),
        obs("inv", "row.unit", unit_text, row_number=1),
        obs("inv", "row.net_mass_kg", "250", row_number=1, normalized="250"),
    )


def run(
    observations: tuple[Observation, ...],
    units: tuple[SupplementaryUnit, ...],
    commands: tuple[Command, ...] = (),
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"),),
            observations=observations,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            supplementary_units=units,
        )
    )


def sup01(state: DraftState) -> bool:
    return any(f.rule_id == "SUP-01" for f in state.findings)


def test_number_of_items_is_read_from_a_quantity_in_pieces() -> None:
    state = run(facts("120", "pcs"), (unit("NAR"),))
    field = state.draft.lines[0].fields["supplementary_units"]
    assert field.value == Decimal(120)
    assert (field.status, field.decision.chosen_by) == (FieldStatus.CHECK, ChosenBy.DERIVED)
    assert state.draft.items[0].supplementary_units == Decimal(120)
    assert not sup01(state)


def test_a_unit_the_quantity_isnt_in_raises_sup01_until_the_user_enters_it() -> None:
    state = run(facts("120", "pcs"), (unit("NPR"),))
    missing = state.draft.lines[0].fields.get("supplementary_units")
    assert missing is None or missing.value is None
    assert sup01(state)
    target = f"lines[{state.draft.lines[0].line_key}].supplementary_units"
    entered = run(facts("120", "pcs"), (unit("NPR"),), (set_value("c1", target, "60", None),))
    assert not sup01(entered)


def test_net_mass_units_come_from_the_net_mass() -> None:
    state = run(facts("120", "pcs"), (unit("TNE"),))
    assert state.draft.lines[0].fields["supplementary_units"].value == Decimal("0.25")


def test_no_unit_required_or_unknown_means_nothing_to_do() -> None:
    for units in ((unit(None),), ()):
        state = run(facts("120", "pcs"), units)
        assert state.draft.supplementary_needs == ()
        assert not sup01(state)
