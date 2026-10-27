"""TARIC document conditions (step 7, DOC-02) and preferences without proof (ORG-02)."""

from decimal import Decimal

from builders import T0, doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import AcceptFinding, Command
from docuai.draft.documents import DocumentInfo
from docuai.draft.duty import DutyRules
from docuai.draft.findings import Finding, Severity
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import (
    Certificate,
    ConditionOption,
    ConditionSet,
    DocumentCondition,
    Measure,
    MeasureSet,
)
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

CODE = "0808108090"
LINE = row("inv", 1)
FACTS = (
    obs("inv", "header.invoice_currency", "EUR"),
    obs("inv", "row.description", "Fresh apples", row_number=1),
    obs("inv", "row.amount", "2.000,00", row_number=1),
    obs("inv", "row.commodity_code", CODE, row_number=1),
    obs("inv", "row.origin", "Turkey", row_number=1),
)
PHYTO = (obs("phyto", "document.number", "PC-0042"), obs("phyto", "document.date", "2026-10-01"))


def condition(kind: str, *options: tuple[str, ...], otherwise: str = "09") -> DocumentCondition:
    return DocumentCondition(
        measure_type=kind,
        description=f"measure {kind}",
        options=tuple(ConditionOption(documents=o) for o in options),
        otherwise=(otherwise,),
        certificates=tuple(Certificate(code=c, description=c) for o in options for c in o),
    )


def conditions(*found: DocumentCondition, origin: str = "TR") -> ConditionSet:
    return ConditionSet(
        code=CODE, origin=origin, reference_date="2026-10-15", source="test", conditions=found
    )


def run(
    facts: tuple[Observation, ...] = FACTS,
    sets: tuple[ConditionSet, ...] = (),
    documents: tuple[DocumentInfo, ...] = (doc("inv", "commercial_invoice"),),
    commands: tuple[Command, ...] = (),
    measures: tuple[MeasureSet, ...] = (),
    duty_rules: DutyRules | None = None,
) -> DraftState:
    rules = {"duty_rules": duty_rules} if duty_rules is not None else {}
    return project(
        ProjectionInputs(
            documents=documents,
            observations=facts,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            measure_conditions=sets,
            measures=measures,
            **rules,
        )
    )


def findings(state: DraftState, rule_id: str) -> list[Finding]:
    return [f for f in state.findings if f.rule_id == rule_id]


def test_a_required_document_in_the_packet_goes_onto_the_item() -> None:
    state = run(
        (*FACTS, *PHYTO),
        (conditions(condition("410", ("N851",))),),
        (doc("inv", "commercial_invoice"), doc("phyto", "phytosanitary_certificate")),
    )
    assert findings(state, "DOC-02") == []
    (item,) = state.draft.items
    (found,) = item.documents
    assert (found.code, found.document_id, found.number, found.date) == (
        "N851", "phyto", "PC-0042", "2026-10-01",
    )  # fmt: skip


def test_a_required_document_not_in_the_packet_is_a_check() -> None:
    state = run(sets=(conditions(condition("410", ("N851",))),))
    (finding,) = findings(state, "DOC-02")
    assert finding.severity is Severity.CHECK  # never a blocker
    assert finding.targets == (f"lines[{LINE}].commodity_code",)
    assert finding.params == {"code": CODE, "required": "measure 410: N851", "kind": "document"}
    assert [a.kind for a in finding.actions] == ["AcceptFinding"]
    assert state.draft.items[0].documents == ()


def test_a_statement_alternative_is_information_not_a_missing_document() -> None:
    organic = condition("750", ("C644",), ("Y929",))
    (finding,) = findings(run(sets=(conditions(organic),)), "DOC-02")
    assert finding.severity is Severity.INFO
    assert finding.params["required"] == "measure 750: C644 / Y929"
    assert finding.params["kind"] == "statement"


def test_any_one_option_meets_the_condition() -> None:
    either = condition("762", ("Y984",), ("N954",), ("N864",))
    state = run(
        sets=(conditions(either),),
        documents=(doc("inv", "commercial_invoice"), doc("eur1", "eur1")),
    )
    assert findings(state, "DOC-02") == []
    assert [d.code for d in state.draft.items[0].documents] == ["N954"]


def test_unmet_conditions_of_a_line_are_one_finding_and_a_check_if_any_needs_a_document() -> None:
    sets = (conditions(condition("750", ("C644",), ("Y929",)), condition("410", ("N851",))),)
    (finding,) = findings(run(sets=sets), "DOC-02")
    assert finding.severity is Severity.CHECK
    assert finding.params["required"] == "measure 750: C644 / Y929; measure 410: N851"


def test_a_condition_that_only_changes_the_duty_is_not_a_requirement() -> None:
    additional_duty = condition("695", ("Y155",), otherwise="01")
    preference = condition("142", ("N954",), otherwise="07")
    state = run(sets=(conditions(additional_duty, preference),))
    assert findings(state, "DOC-02") == []
    assert state.draft.document_requirements == ()


def test_conditions_for_another_origin_do_not_apply() -> None:
    state = run(sets=(conditions(condition("410", ("N851",)), origin="CN"),))
    assert findings(state, "DOC-02") == []


def test_an_accepted_doc02_stays_with_the_note() -> None:
    accept = AcceptFinding(
        command_id="c1", packet_id="pkt-1", actor="usr-1", created_at=T0,
        target=f"lines[{LINE}].commodity_code", finding_id=f"DOC-02:lines[{LINE}].commodity_code",
    )  # fmt: skip
    (finding,) = findings(
        run(sets=(conditions(condition("410", ("N851",))),), commands=(accept,)), "DOC-02"
    )
    assert finding.accepted


PREFERENCE = f"lines[{LINE}].preference"


def test_a_claimed_preference_without_proof_of_origin_is_a_check() -> None:
    state = run(commands=(set_value("c1", PREFERENCE, "300", before=None),))
    (finding,) = findings(state, "ORG-02")
    assert finding.severity is Severity.CHECK
    assert (finding.targets, finding.params) == ((PREFERENCE,), {"preference": "300"})


def test_an_atr_or_a_certificate_of_origin_is_not_a_proof_of_preferential_origin() -> None:
    documents = (
        doc("inv", "commercial_invoice"),
        doc("atr", "atr"),
        doc("coo", "certificate_of_origin"),
    )
    state = run(documents=documents, commands=(set_value("c1", PREFERENCE, "300", None),))
    assert len(findings(state, "ORG-02")) == 1


def test_a_eur1_stating_the_lines_origin_proves_the_preference() -> None:
    documents = (doc("inv", "commercial_invoice"), doc("eur1", "eur1"))
    claim = (set_value("c1", PREFERENCE, "300", None),)
    turkey = (*FACTS, obs("eur1", "document.origin", "Turkey"))
    assert findings(run(turkey, documents=documents, commands=claim), "ORG-02") == []
    # A EUR.1 nothing could be read from states no origin: it proves nothing for the line.
    assert len(findings(run(documents=documents, commands=claim), "ORG-02")) == 1


def test_no_preference_and_the_customs_union_need_no_proof_of_origin() -> None:
    for code in ("100", "400"):
        state = run(commands=(set_value("c1", PREFERENCE, code, None),))
        assert findings(state, "ORG-02") == [], code


def zero_duty(kind: str) -> MeasureSet:
    measure = Measure(
        measure_type=kind,
        description=f"measure {kind}",
        duty_rate="0.000 % ",
        ad_valorem_percent=Decimal(0),
        additional_code=None,
    )
    return MeasureSet(code=CODE, origin="TR", reference_date="2026-10-15", measures=(measure,))


def test_the_customs_union_duty_with_an_atr_is_not_an_origin_preference() -> None:
    state = run(
        (*FACTS, obs("atr", "document.number", "A 1")),
        documents=(doc("inv", "commercial_invoice"), doc("atr", "atr")),
        measures=(zero_duty("106"),),
    )
    assert state.draft.duties[0].preference
    assert findings(state, "ORG-02") == []


def test_a_preferential_duty_in_the_estimate_needs_a_proof_of_origin() -> None:
    # Duty rules that (wrongly) take a certificate of origin as proof: ORG-02 still asks.
    lenient = DutyRules(third_country=("103",), preferences={"142": ("certificate_of_origin",)})
    state = run(
        (*FACTS, obs("coo", "document.number", "C 1")),
        documents=(doc("inv", "commercial_invoice"), doc("coo", "certificate_of_origin")),
        measures=(zero_duty("142"),),
        duty_rules=lenient,
    )
    (finding,) = findings(state, "ORG-02")
    assert finding.params == {"preference": "142 measure 142"}


def test_lines_of_one_item_share_one_finding() -> None:
    two = (
        *FACTS,
        obs("inv", "row.description", "More apples", row_number=2),
        obs("inv", "row.amount", "1.000,00", row_number=2),
        obs("inv", "row.commodity_code", CODE, row_number=2),
        obs("inv", "row.origin", "Turkey", row_number=2),
    )
    state = run(two, (conditions(condition("410", ("N851",))),))
    assert len(state.draft.document_requirements) == 2
    (finding,) = findings(state, "DOC-02")
    assert finding.params["required"] == "measure 410: N851"


STATEMENT = (
    obs("inv", "document.number", "2024-118"),
    obs("inv", "document.date", "2026-10-01"),
    obs("inv", "document.origin_statement", "The exporter of the products covered by this"),
)


def test_an_origin_statement_on_the_invoice_proves_the_preference() -> None:
    state = run(facts=(*FACTS, *STATEMENT), commands=(set_value("c1", PREFERENCE, "300", None),))
    assert findings(state, "ORG-02") == []
    (declaration,) = state.draft.supporting_documents
    assert (declaration.doc_type, declaration.number, declaration.date) == (
        "origin_declaration", "2024-118", "2026-10-01"
    )  # fmt: skip


def test_an_invoice_without_a_statement_is_no_supporting_document() -> None:
    state = run(facts=(*FACTS, *STATEMENT[:2]))
    assert state.draft.supporting_documents == ()


def test_an_origin_statement_meets_a_condition_asking_for_an_origin_declaration() -> None:
    state = run(facts=(*FACTS, *STATEMENT), sets=(conditions(condition("142", ("N864",))),))
    (requirement,) = state.draft.document_requirements
    assert [(d.code, d.number) for d in requirement.met_by] == [("N864", "2024-118")]
