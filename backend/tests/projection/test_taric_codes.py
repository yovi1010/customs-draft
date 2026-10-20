"""TARIC answers in the projection: completed codes, HS-01 and HS-02."""

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.hs import HsSuggestion, SuggestedCode
from docuai.draft.model import ChosenBy, DraftField, DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import CodeLookup, GoodsCode
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")
ON = "2026-09-15"


def facts(code: str) -> tuple[Observation, ...]:
    return (
        obs("inv", "row.description", "PVC granules", row_number=1),
        obs("inv", "row.commodity_code", code, row_number=1),
    )


def run(
    code: str, lookups: tuple[CodeLookup, ...], commands: tuple[Command, ...] = ()
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV,),
            observations=facts(code),
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            code_lookups=lookups,
        )
    )


def goods(code: str) -> GoodsCode:
    return GoodsCode(code=code, description=f"text {code}", declarable=True)


def rules(state: DraftState) -> set[str]:
    return {f.rule_id for f in state.findings} & {"HS-01", "HS-02"}


def test_a_code_with_one_declarable_completion_takes_it_for_checking() -> None:
    lookup = CodeLookup(printed="390410", reference_date=ON, status="completed", code="3904100080")
    state = run("3904 10", (lookup,))
    field = state.draft.lines[0].fields["commodity_code"]
    assert field.value == "3904100080"
    assert field.status is FieldStatus.CHECK
    assert field.decision.chosen_by is ChosenBy.DERIVED
    assert field.decision.candidates[0].value == "390410"  # the printed code stays a candidate
    assert rules(state) == set()


def test_several_completions_leave_the_code_as_printed_and_ask() -> None:
    lookup = CodeLookup(
        printed="39041000",
        reference_date=ON,
        status="ambiguous",
        candidates=(goods("3904100010"), goods("3904100080")),
    )
    state = run("39041000", (lookup,))
    assert state.draft.lines[0].fields["commodity_code"].value == "39041000"
    (finding,) = [f for f in state.findings if f.rule_id == "HS-02"]
    assert "3904100080" in str(finding.params["candidates"])


def test_an_unknown_or_undeclarable_code_raises_hs01() -> None:
    for status in ("invalid", "not_found"):
        lookup = CodeLookup(printed="3904100000", reference_date=ON, status=status)
        assert rules(run("3904100000", (lookup,))) == {"HS-01"}


def test_a_valid_code_or_no_answer_raises_nothing() -> None:
    valid = CodeLookup(printed="8481808190", reference_date=ON, status="valid", code="8481808190")
    assert rules(run("8481808190", (valid,))) == set()
    assert rules(run("8481808190", ())) == set()


def test_a_code_the_user_typed_is_checked_too() -> None:
    printed = CodeLookup(printed="8481808190", reference_date=ON, status="valid", code="8481808190")
    typed = CodeLookup(printed="1234567890", reference_date=ON, status="not_found")
    state = run("8481808190", (printed,))
    target = f"lines[{state.draft.lines[0].line_key}].commodity_code"
    command = set_value("c1", target, "1234567890", "8481808190")
    assert rules(run("8481808190", (printed, typed), (command,))) == {"HS-01"}


def test_a_line_without_a_code_takes_the_first_suggestion_and_an_entry_wins() -> None:
    no_code = (obs("inv", "row.description", "Expanded perlite", row_number=1),)
    first = project(
        ProjectionInputs(
            documents=(INV,), observations=no_code, commands=(),
            precedence=load_precedence(), tolerances=load_tolerances(),
        )
    )  # fmt: skip
    key = first.draft.lines[0].line_key
    suggestion = HsSuggestion(
        line_key=key,
        suggester_version="v",
        codes=(
            SuggestedCode(
                code="6806209000", description="Other", reasoning="r", sources=(), support=2
            ),
        ),
    )

    def with_suggestion(commands: tuple[Command, ...] = ()) -> DraftState:
        return project(
            ProjectionInputs(
                documents=(INV,), observations=no_code, commands=commands,
                precedence=load_precedence(), tolerances=load_tolerances(),
                hs_suggestions=(suggestion,),
            )
        )  # fmt: skip

    field = with_suggestion().draft.lines[0].fields["commodity_code"]
    assert (field.value, field.status, field.decision.chosen_by) == (
        "6806209000", FieldStatus.CHECK, ChosenBy.SUGGESTION,
    )  # fmt: skip
    entered = with_suggestion(
        (set_value("c1", f"lines[{key}].commodity_code", "6806100000", None),)
    )
    assert entered.draft.lines[0].fields["commodity_code"].value == "6806100000"
    assert entered.draft.hs_suggestions == (suggestion,)  # still offered as alternatives


def test_ranked_completions_of_a_printed_code_fill_it_for_checking() -> None:
    lookup = CodeLookup(
        printed="39041000",
        reference_date=ON,
        status="ambiguous",
        candidates=tuple(goods(f"39041000{n}") for n in ("15", "25", "80", "85")),
    )
    key = run("39041000", (lookup,)).draft.lines[0].line_key

    def ranked(*codes: str) -> HsSuggestion:
        return HsSuggestion(
            line_key=key,
            suggester_version="v",
            codes=tuple(
                SuggestedCode(code=c, description="d", reasoning="r", sources=(), support=0)
                for c in codes
            ),
        )

    def field_with(suggestion: HsSuggestion) -> DraftField:
        state = project(
            ProjectionInputs(
                documents=(INV,), observations=facts("39041000"), commands=(),
                precedence=load_precedence(), tolerances=load_tolerances(),
                code_lookups=(lookup,), hs_suggestions=(suggestion,),
            )
        )  # fmt: skip
        return state.draft.lines[0].fields["commodity_code"]

    field = field_with(ranked("3904100080", "3904100085"))
    assert (field.value, field.status, field.decision.chosen_by) == (
        "3904100080", FieldStatus.CHECK, ChosenBy.SUGGESTION,
    )  # fmt: skip
    assert field.decision.candidates[0].value == "39041000"
    # A suggestion that leaves the printed code is never put in its place.
    assert field_with(ranked("3916100090")).value == "39041000"
