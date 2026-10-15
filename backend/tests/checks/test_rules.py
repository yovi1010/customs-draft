from decimal import Decimal

import pytest
from builders import doc, obs, row

from docuai.checks.catalogue import Tolerance, load_tolerances
from docuai.draft.findings import Severity
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL = doc("inv", "commercial_invoice"), doc("pl", "packing_list")


def run(observations: list[Observation]) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, PL),
            observations=tuple(observations),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def line(
    n: int, amount: str, net: str | None = None, gross: str | None = None
) -> list[Observation]:
    found = [obs("inv", "row.amount", amount, row_number=n)]
    if net is not None:
        found.append(obs("inv", "row.net_mass_kg", net, row_number=n))
    if gross is not None:
        found.append(obs("inv", "row.gross_mass_kg", gross, row_number=n))
    return found


def test_tolerance_uses_the_larger_of_absolute_and_relative() -> None:
    tolerance = Tolerance(absolute=Decimal("0.01"), relative=Decimal("0.02"))
    assert tolerance.allows(Decimal(102), Decimal(100))
    assert not tolerance.allows(Decimal("102.01"), Decimal(100))


def test_mass02_flags_line_and_total() -> None:
    state = run(
        line(1, "10,00", net="120", gross="100")
        + line(2, "10,00", net="50", gross="60")
        + [obs("pl", "header.gross_mass_kg", "150"), obs("inv", "header.invoice_total", "20,00")]
    )
    ids = {f.finding_id for f in state.findings}
    assert f"MASS-02:lines[{row('inv', 1)}].net_mass_kg" in ids
    assert "MASS-02:header.gross_mass_kg" in ids  # Σ net 170 > gross 150
    assert f"MASS-02:lines[{row('inv', 2)}].net_mass_kg" not in ids


@pytest.mark.parametrize(
    ("total", "raised"), [("2.000,00", False), ("2.000,01", False), ("2.000,50", True)]
)
def test_val01_compares_line_sum_with_invoice_total(total: str, raised: bool) -> None:
    state = run(
        line(1, "1.200,00") + line(2, "800,00") + [obs("inv", "header.invoice_total", total)]
    )
    found = [f for f in state.findings if f.rule_id == "VAL-01"]
    assert bool(found) is raised
    if found:
        assert found[0].params["difference"] == "-0.50"
        assert found[0].impact == Decimal("0.50")
        assert found[0].severity is Severity.DECISION


def test_val01_waits_for_every_line_amount() -> None:
    state = run(
        [
            *line(1, "1.200,00"),
            obs("inv", "row.description", "no amount", row_number=2),
            obs("inv", "header.invoice_total", "9.999,00"),
        ]
    )
    assert not [f for f in state.findings if f.rule_id == "VAL-01"]
