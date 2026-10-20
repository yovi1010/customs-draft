"""Company memory: a supplier's own package term, mapped once by a user, read again later."""

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import SetValue
from docuai.draft.memory import CompanyMemory, RememberedTerm, learned_package_kinds
from docuai.draft.model import ChosenBy, DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")
PL = doc("pl", "packing_list")
CMR = doc("cmr", "cmr")
LINE = (obs("inv", "row.description", "EPS beads", row_number=1),)
SUPER_SACK = obs("pl", "header.packages_kind", "SS6")
MEMORY = CompanyMemory(package_kinds=(RememberedTerm(printed="ss6", code="JB"),))
EMPTY = CompanyMemory()


def run(
    observations: tuple[Observation, ...],
    memory: CompanyMemory = EMPTY,
    commands: tuple[SetValue, ...] = (),
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, PL, CMR),
            observations=(*LINE, *observations),
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            memory=memory,
        )
    )


def test_an_unknown_package_term_stays_empty_without_memory() -> None:
    field = run((SUPER_SACK,)).draft.header["packages_kind"]
    assert field.value is None


def test_a_remembered_term_fills_the_field_for_checking() -> None:
    field = run((SUPER_SACK,), MEMORY).draft.header["packages_kind"]
    assert (field.value, field.status) == ("JB", FieldStatus.CHECK)
    assert field.decision.chosen_by is ChosenBy.MEMORY
    assert field.decision.candidates[0].evidence is not None
    assert field.decision.candidates[0].evidence.printed == "SS6"


def test_terms_are_compared_folded_not_fuzzily() -> None:
    spaced = obs("pl", "header.packages_kind", "  ss6 ")
    assert run((spaced,), MEMORY).draft.header["packages_kind"].value == "JB"
    other = obs("pl", "header.packages_kind", "SS-6")
    assert run((other,), MEMORY).draft.header["packages_kind"].value is None


def test_a_remembered_term_still_shows_a_disagreement() -> None:
    bags = obs("cmr", "header.packages_kind", "bags")
    field = run((SUPER_SACK, bags), MEMORY).draft.header["packages_kind"]
    assert field.status is FieldStatus.DECISION
    assert {c.value for c in field.decision.candidates} == {"JB", "BG"}


def test_the_last_remembered_code_wins() -> None:
    memory = CompanyMemory(
        package_kinds=(
            RememberedTerm(printed="ss6", code="BG"),
            RememberedTerm(printed="ss6", code="JB"),
        )
    )
    assert memory.package_kind("SS6") == "JB"


def test_a_users_package_kind_teaches_the_unknown_terms_printed() -> None:
    known = obs("cmr", "header.packages_kind", "pallets")
    state = run((SUPER_SACK, known))
    command = set_value("cmd-1", "header.packages_kind", "JB", None)
    learned = learned_package_kinds(command, (SUPER_SACK, known), state.documents)
    assert learned == (RememberedTerm(printed="ss6", code="JB"),)


def test_only_a_users_known_package_kind_teaches() -> None:
    state = run((SUPER_SACK,))
    system = set_value("cmd-1", "header.packages_kind", "JB", None).model_copy(
        update={"actor": "system:test"}
    )
    unknown = set_value("cmd-2", "header.packages_kind", "zz", None)
    other_field = set_value("cmd-3", "header.incoterm", "FCA", None)
    for command in (system, unknown, other_field):
        assert learned_package_kinds(command, (SUPER_SACK,), state.documents) == ()


def test_terms_of_unusable_documents_are_not_learned() -> None:
    state = run((SUPER_SACK,))
    excluded = tuple(d.model_copy(update={"excluded": True}) for d in state.documents)
    command = set_value("cmd-1", "header.packages_kind", "JB", None)
    assert learned_package_kinds(command, (SUPER_SACK,), excluded) == ()
