"""Projection on hand-written facts: precedence, commands, determinism."""

from decimal import Decimal

import pytest
from builders import choose, clear, doc, obs, row, set_value
from pydantic import ValidationError

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import ChosenBy, FieldStatus, OutcomeStatus
from docuai.draft.precedence import load_precedence
from docuai.projection.project import ProjectionInputs, project

TABLE = load_precedence()
INV = doc("inv", "commercial_invoice")
PL = doc("pl", "packing_list")
CMR = doc("cmr", "cmr")

BASE = (
    obs("inv", "header.invoice_total", "2.000,00"),
    obs("inv", "header.invoice_currency", "eur"),
    obs("inv", "header.gross_mass_kg", "1.230,00"),
    obs("pl", "header.gross_mass_kg", "1.226,00"),
    obs("inv", "row.description", "Ball valve", row_number=1),
    obs("inv", "row.amount", "1.200,00", row_number=1),
    obs("inv", "row.description", "Gate valve", row_number=2),
    obs("inv", "row.amount", "800,00", row_number=2),
)


def run(observations=BASE, commands=(), documents=(INV, PL)):  # type: ignore[no-untyped-def]
    return project(
        ProjectionInputs(
            documents=tuple(documents),
            observations=tuple(observations),
            commands=tuple(commands),
            precedence=TABLE,
            tolerances=load_tolerances(),
        )
    )


def test_bundled_precedence_table_loads() -> None:
    assert TABLE.order_for("header.gross_mass_kg")[0] == "packing_list"
    assert TABLE.order_for("header.invoice_total")[0] == "commercial_invoice"


def test_precedence_table_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="unknown field"):
        load_precedence(
            "version: 1\ncheck_below_confidence: '0.8'\nline_drivers: []\ndefault_order: []\n"
            "groups: {g: {order: [cmr], fields: [header.nope]}}\n"
        )


def test_precedence_picks_packing_list_mass_and_marks_the_disagreement() -> None:
    gross = run().draft.header["gross_mass_kg"]
    assert gross.value == Decimal("1226.00")
    assert gross.status is FieldStatus.DECISION
    assert gross.decision.rule == "precedence:packing_list"
    assert [c.doc_type for c in gross.decision.candidates] == ["packing_list", "commercial_invoice"]


def test_agreeing_and_missing_fields() -> None:
    header = run().draft.header
    assert header["invoice_currency"].value == "EUR"
    assert header["invoice_currency"].status is FieldStatus.AUTO
    assert header["incoterm"].status is FieldStatus.MISSING
    assert header["incoterm"].decision.chosen_by is ChosenBy.NO_SOURCE


def test_low_confidence_value_is_a_check() -> None:
    state = run([obs("inv", "header.incoterm", "FCA", confidence="0.5")])
    assert state.draft.header["incoterm"].status is FieldStatus.CHECK


def test_lines_follow_invoice_rows() -> None:
    lines = run().draft.lines
    assert [line.line_key for line in lines] == [row("inv", 1), row("inv", 2)]
    assert lines[0].fields["amount"].value == Decimal("1200.00")


def test_set_value_is_applied_and_marked_edited() -> None:
    state = run(commands=[set_value("c1", "header.gross_mass_kg", "1240", before="1226.00")])
    gross = state.draft.header["gross_mass_kg"]
    assert (gross.value, gross.status) == (Decimal(1240), FieldStatus.EDITED)
    assert gross.decision.command_id == "c1"
    assert len(gross.decision.candidates) == 2  # sources stay visible in the inspector
    assert state.commands[0].status is OutcomeStatus.APPLIED
    assert not state.commands[0].stale


def test_choose_candidate_and_clear_value() -> None:
    invoice_mass = BASE[2].observation_id
    state = run(
        commands=[
            choose("c1", "header.gross_mass_kg", invoice_mass, before="1226.00"),
            clear("c2", "header.invoice_currency", before="EUR"),
        ]
    )
    assert state.draft.header["gross_mass_kg"].value == Decimal("1230.00")
    assert state.draft.header["invoice_currency"].value is None
    assert state.draft.header["invoice_currency"].status is FieldStatus.EDITED


def test_unreadable_user_value_changes_nothing() -> None:
    state = run(commands=[set_value("c1", "header.gross_mass_kg", "about 12", before="1226.00")])
    assert state.draft.header["gross_mass_kg"].value == Decimal("1226.00")
    assert state.commands[0].status is OutcomeStatus.INVALID


def test_projection_is_deterministic() -> None:
    commands = [set_value("c1", f"lines[{row('inv', 1)}].origin", "TR", before=None)]
    assert run(commands=commands) == run(commands=commands)
