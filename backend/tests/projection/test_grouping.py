"""Step 7: goods lines grouped into declaration items by commodity code and origin."""

from decimal import Decimal

from builders import T0, doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command, SetGrouping
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")


def line(n: int, code: str | None, origin: str, gross: str, amount: str) -> tuple[Observation, ...]:
    found = [
        obs("inv", "row.description", f"Valve {n}", row_number=n),
        obs("inv", "row.origin", origin, row_number=n),
        obs("inv", "row.gross_mass_kg", gross, row_number=n, normalized=gross),
        obs("inv", "row.amount", amount, row_number=n),
    ]
    if code:
        found.append(obs("inv", "row.commodity_code", code, row_number=n))
    return tuple(found)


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


FACTS = (
    *line(1, "8481808190", "Turkey", "100", "1.000,00"),
    *line(2, "8481808190", "Turkey", "50", "500,00"),
    *line(3, "8481808190", "Germany", "20", "200,00"),
    *line(4, None, "Turkey", "10", "100,00"),
)


def test_lines_with_the_same_code_and_origin_are_one_item_with_sums() -> None:
    items = run(FACTS).draft.items
    assert [len(item.line_keys) for item in items] == [2, 1, 1]
    first = items[0]
    assert (first.gross_mass_kg, first.amount) == (Decimal(150), Decimal("1500.00"))
    assert first.description == "Valve 1; Valve 2"
    assert [item.number for item in items] == [1, 2, 3]


def test_grouping_can_be_turned_off_per_packet() -> None:
    off = SetGrouping(
        command_id="c1", packet_id="pkt-1", actor="usr-1", created_at=T0, target="packet",
        enabled=False,
    )  # fmt: skip
    assert len(run(FACTS, (off,)).draft.items) == 4
