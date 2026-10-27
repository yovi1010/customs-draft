"""HS-00 (a line without a declarable code) and HS-03 (TARIC not consulted for the code)."""

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.findings import Finding, Severity
from docuai.draft.hs import HsSuggestion, SuggestedCode
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import CodeLookup
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

ON = "2026-09-15"
SUGGESTION = HsSuggestion(
    line_key="",  # set per test: the line key depends on the row id
    suggester_version="hs_suggest.v1:test",
    codes=(
        SuggestedCode(
            code="6806200000", description="Expanded clays", reasoning="", sources=(), support=0
        ),
    ),
)


def facts(code: str | None) -> tuple[Observation, ...]:
    found = [obs("inv", "row.description", "Expanded perlite", row_number=1)]
    if code is not None:
        found.append(obs("inv", "row.commodity_code", code, row_number=1))
    return tuple(found)


def run(
    code: str | None,
    lookups: tuple[CodeLookup, ...] = (),
    commands: tuple[Command, ...] = (),
    suggest: bool = False,
) -> tuple[Finding, ...]:
    def inputs(suggestions: tuple[HsSuggestion, ...]) -> ProjectionInputs:
        return ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"),),
            observations=facts(code),
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            code_lookups=lookups,
            hs_suggestions=suggestions,
        )

    if not suggest:
        return project(inputs(())).findings
    key = project(inputs(())).draft.lines[0].line_key
    return project(inputs((SUGGESTION.model_copy(update={"line_key": key}),))).findings


def of(findings: tuple[Finding, ...], rule_id: str) -> list[Finding]:
    return [f for f in findings if f.rule_id == rule_id]


def test_a_line_without_a_code_is_a_decision_in_the_queue() -> None:
    (finding,) = of(run(None), "HS-00")
    assert finding.severity is Severity.DECISION
    assert finding.targets[0].endswith(".commodity_code")
    assert [a.label_key for a in finding.actions] == [
        "workspace.action.enter_value",
        "workspace.action.keep_as_is",
    ]


def test_a_suggested_code_is_offered_first_and_taking_it_settles_the_line() -> None:
    (finding,) = of(run(None, suggest=True), "HS-00")
    first = finding.actions[0]
    assert (first.kind, first.label_key) == ("SetValue", "workspace.action.use_suggested_code")
    assert first.payload == {"value": "6806200000"}
    assert finding.params["code"] == "6806200000"
    taken = set_value("c1", first.target, "6806200000", "6806200000")
    valid = CodeLookup(printed="6806200000", reference_date=ON, status="valid", code="6806200000")
    assert of(run(None, (valid,), (taken,), suggest=True), "HS-00") == []


def test_a_valid_code_raises_nothing() -> None:
    valid = CodeLookup(printed="6806200000", reference_date=ON, status="valid", code="6806200000")
    found = run("6806 20 00 00", (valid,))
    assert of(found, "HS-00") == []
    assert of(found, "HS-03") == []


def test_a_code_taric_completed_counts_as_consulted() -> None:
    done = CodeLookup(printed="68062000", reference_date=ON, status="completed", code="6806200000")
    found = run("6806 20 00", (done,))
    assert of(found, "HS-00") == []
    assert of(found, "HS-03") == []


def test_a_code_taric_was_not_asked_about_is_an_info_finding() -> None:
    found = run("6806200000")
    assert of(found, "HS-00") == []
    (finding,) = of(found, "HS-03")
    assert finding.severity is Severity.INFO
    assert finding.params["code"] == "6806200000"


def test_an_incomplete_code_taric_was_not_asked_about_still_needs_a_code() -> None:
    found = run("680620")
    assert len(of(found, "HS-00")) == 1
    assert of(found, "HS-03") == []  # one finding for the line is enough


def test_hs01_and_hs02_speak_for_their_codes() -> None:
    bad = CodeLookup(printed="6806200000", reference_date=ON, status="not_found")
    assert of(run("6806200000", (bad,)), "HS-00") == []
    several = CodeLookup(printed="680620", reference_date=ON, status="ambiguous")
    assert of(run("680620", (several,)), "HS-00") == []
