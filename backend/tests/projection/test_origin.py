"""Origin from proof-of-origin documents (precedence group "origin", only_listed)."""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, COO, ATR = (
    doc("inv", "commercial_invoice"),
    doc("coo", "certificate_of_origin"),
    doc("atr", "atr"),
)
LINES = (
    obs("inv", "row.description", "PVC granules", row_number=1),
    obs("inv", "row.origin", "Belgium", row_number=1),
    obs("inv", "row.description", "PVC powder", row_number=2),
)


def run(observations: tuple[Observation, ...], documents: tuple[DocumentInfo, ...]) -> DraftState:
    return project(
        ProjectionInputs(
            documents=documents,
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_a_certificates_origin_applies_to_every_line_and_ranks_first() -> None:
    state = run((*LINES, obs("coo", "document.origin", "Germany")), (INV, COO))
    first, second = (line.fields["origin"] for line in state.draft.lines)
    assert (first.value, first.status) == ("DE", FieldStatus.DECISION)  # the invoice says BE
    assert (second.value, second.decision.candidates[0].doc_type) == ("DE", "certificate_of_origin")


def test_an_atr_never_supplies_an_origin() -> None:
    state = run((*LINES, obs("atr", "document.origin", "Türkiye")), (INV, ATR))
    first, second = (line.fields["origin"] for line in state.draft.lines)
    assert (first.value, first.status) == ("BE", FieldStatus.AUTO)
    assert second.value is None
