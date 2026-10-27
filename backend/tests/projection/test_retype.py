"""A retyped document uses the facts its new type's extractor read (§3 rule 1, §5.2)."""

from builders import T0, doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command, Revert, SetDocumentType
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.projection.project import ProjectionInputs, project

# Read first as a packing list (one row), then again as an invoice (two rows).
FACTS = (
    obs("d", "row.description", "PVC granules", row_number=1, extractor="extract_packing_list"),
    obs("d", "row.description", "PVC granules S-70", row_number=1, extractor="extract_invoice"),
    obs("d", "row.description", "PVC granules S-65", row_number=2, extractor="extract_invoice"),
)
RETYPE = SetDocumentType(
    command_id="c1", packet_id="p", actor="usr-1", created_at=T0,
    target="documents[d].type", doc_type="commercial_invoice",
)  # fmt: skip


def run(*commands: Command) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("d", "packing_list"),),
            observations=FACTS,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def descriptions(state: DraftState) -> list[object]:
    return [line.fields["description"].value for line in state.draft.lines]


def test_retyped_as_invoice_uses_the_invoice_extractors_facts_only() -> None:
    assert descriptions(run(RETYPE)) == ["PVC granules S-70", "PVC granules S-65"]


def test_a_reverted_type_uses_the_detected_types_facts_again() -> None:
    undo = Revert(
        command_id="c2", packet_id="p", actor="usr-1", created_at=T0,
        target="documents[d].type", reverted_command_id="c1",
    )  # fmt: skip
    state = run(RETYPE, undo)
    assert state.documents[0].doc_type == "packing_list"
    assert "PVC granules S-70" not in descriptions(state)  # the invoice reading stays unused


def test_retyped_as_a_type_without_an_extractor_gives_no_values() -> None:
    other = RETYPE.model_copy(update={"doc_type": "other"})
    assert run(other).draft.lines == ()
