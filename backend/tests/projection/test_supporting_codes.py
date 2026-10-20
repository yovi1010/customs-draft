"""A commodity code printed on a supporting document fills a line whose invoice prints none."""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftField, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")
T1 = doc("t1", "transit_declaration")
INVOICE_ROW = (
    obs("inv", "row.description", "PE - HDPE PIPE - HOSTALEN CRP100 BLACK", row_number=1),
)
TRANSIT_ITEM = (
    obs("t1", "row.description", "PE - HDPE PIPE - HDSTALEN CRP100 BLACK", row_number=1),
    obs("t1", "row.commodity_code", "39012090", row_number=1),
)


def code(observations: tuple[Observation, ...]) -> DraftField:
    state = project(
        ProjectionInputs(
            documents=(INV, T1),
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    (line,) = state.draft.lines
    return line.fields["commodity_code"]


def test_the_transit_declarations_code_fills_the_line() -> None:
    field = code((*INVOICE_ROW, *TRANSIT_ITEM))
    assert (field.value, field.status) == ("39012090", FieldStatus.AUTO)
    assert field.decision.rule == "precedence:transit_declaration"


def test_a_code_the_invoice_prints_is_never_contested() -> None:
    printed = obs("inv", "row.commodity_code", "3901209000", row_number=1)
    field = code((*INVOICE_ROW, printed, *TRANSIT_ITEM))
    assert (field.value, field.status) == ("3901209000", FieldStatus.AUTO)
    assert [c.doc_type for c in field.decision.candidates] == ["commercial_invoice"]
