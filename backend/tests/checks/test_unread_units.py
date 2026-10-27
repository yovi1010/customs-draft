"""MASS-04: a weight printed in a unit nobody could read is shown, never used as kg."""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.findings import Finding
from docuai.draft.model import DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL = doc("inv", "commercial_invoice"), doc("pl", "packing_list")
LINE = (
    obs("inv", "row.description", "PVC granules", row_number=1),
    obs("inv", "row.amount", "100,00", row_number=1),
)


def run(observations: tuple[Observation, ...]) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, PL),
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def mass_04(state: DraftState) -> dict[str, Finding]:
    return {f.targets[0]: f for f in state.findings if f.rule_id == "MASS-04"}


def test_an_unread_line_mass_targets_its_line_and_fills_nothing() -> None:
    unread = obs("inv", "row.net_mass_kg.unit_unread", "1.226 т", row_number=1)
    state = run((*LINE, unread))
    (line,) = state.draft.lines
    assert line.fields["net_mass_kg"].status is FieldStatus.MISSING
    found = mass_04(state)
    target = f"lines[{line.line_key}].net_mass_kg"
    assert set(found) == {target}
    assert found[target].params == {"printed": "1.226 т"}
    assert found[target].observation_ids == (unread.observation_id,)
    assert line.fields["net_mass_kg"].decision.finding_ids == (f"MASS-04:{target}",)


def test_another_document_still_gives_the_mass_and_the_unread_one_is_reported() -> None:
    state = run(
        (
            *LINE,
            obs("pl", "header.gross_mass_kg", "1226", normalized="1226"),
            obs("inv", "header.gross_mass_kg.unit_unread", "1,226 tn"),
        )
    )
    assert state.draft.header["gross_mass_kg"].value == 1226
    assert set(mass_04(state)) == {"header.gross_mass_kg"}


def test_an_unread_mass_on_a_row_no_line_took_targets_its_document() -> None:
    stray = obs("pl", "row.gross_mass_kg.unit_unread", "22,5 Ztr", row_number=7)
    found = mass_04(run((*LINE, stray)))
    assert set(found) == {"documents[pl]"}
    assert found["documents[pl]"].params["printed"] == "22,5 Ztr"


def test_two_unread_masses_for_one_field_are_one_finding() -> None:
    state = run(
        (
            *LINE,
            obs("inv", "header.gross_mass_kg.unit_unread", "1,226 tn"),
            obs("pl", "header.gross_mass_kg.unit_unread", "1.226 т"),
        )
    )
    (finding,) = mass_04(state).values()
    assert finding.params["printed"] == "1,226 tn; 1.226 т"
    assert len(finding.observation_ids) == 2


def test_no_unread_mass_no_finding() -> None:
    assert not mass_04(run((*LINE, obs("inv", "row.net_mass_kg", "5", row_number=1))))
