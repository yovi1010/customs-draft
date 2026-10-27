"""A proof of preferential origin counts for a line only when it is for that line.

It must state the line's origin, and when it names an invoice (or is printed on one) it
covers that invoice's lines only. An origin text on the invoice is a proof only when its
wording is an invoice declaration (origin_proofs.yaml).
"""

from decimal import Decimal

from builders import doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.documents import DocumentInfo
from docuai.draft.findings import Finding, Severity
from docuai.draft.model import DraftState
from docuai.draft.origin_proofs import is_invoice_declaration, load_origin_proof_rules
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

CODE = "3904100080"
INV, INV2, EUR1 = (
    doc("inv", "commercial_invoice"),
    doc("inv2", "commercial_invoice"),
    doc("eur1", "eur1"),
)
FIRST, SECOND = row("inv", 1), row("inv2", 1)


def goods(document_id: str, origin: str = "Turkey") -> tuple[Observation, ...]:
    return (
        obs(document_id, "header.invoice_currency", "EUR"),
        obs(document_id, "document.number", f"{document_id.upper()}-118"),
        obs(document_id, "row.description", f"PVC granules {document_id}", row_number=1),
        obs(document_id, "row.amount", "2.000,00", row_number=1),
        obs(document_id, "row.commodity_code", CODE, row_number=1),
        obs(document_id, "row.origin", origin, row_number=1),
    )


DECLARATION = (
    "The exporter of the products covered by this document (customs authorisation No TR/1)"
)


def statement(document_id: str, text: str = DECLARATION) -> Observation:
    return obs(document_id, "document.origin_statement", text)


def claim(*line_keys: str) -> tuple[Command, ...]:
    return tuple(
        set_value(f"c{i}", f"lines[{key}].preference", "300", None)
        for i, key in enumerate(line_keys)
    )


def measure(kind: str, rate: str) -> Measure:
    return Measure(
        measure_type=kind,
        description=f"measure {kind}",
        duty_rate=f"{rate} % ",
        ad_valorem_percent=Decimal(rate),
        additional_code=None,
    )


TARIFF = MeasureSet(
    code=CODE,
    origin="TR",
    reference_date="2026-10-15",
    measures=(measure("103", "6.5"), measure("142", "0")),
)


def run(
    facts: tuple[Observation, ...],
    documents: tuple[DocumentInfo, ...] = (INV,),
    commands: tuple[Command, ...] = (),
    sets: tuple[ConditionSet, ...] = (),
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=documents,
            observations=facts,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            measures=(TARIFF,),
            measure_conditions=sets,
        )
    )


def findings(state: DraftState, rule_id: str) -> list[Finding]:
    return [f for f in state.findings if f.rule_id == rule_id]


def flagged(state: DraftState) -> list[str]:
    return [f.targets[0] for f in findings(state, "ORG-02")]


def test_an_origin_text_that_is_no_declaration_is_no_proof() -> None:
    copied = statement("inv", "Country of origin: China")
    state = run((*goods("inv"), copied), commands=claim(FIRST))
    assert state.draft.supporting_documents == ()
    assert flagged(state) == [f"lines[{FIRST}].preference"]
    assert state.draft.duties[0].measure_type == "103"
    (info,) = findings(state, "ORG-03")
    assert info.severity is Severity.INFO
    assert info.targets == ("documents[inv]",)
    assert info.params == {"statement": "Country of origin: China"}
    assert info.observation_ids == (copied.observation_id,)


def test_an_invoice_declaration_proves_the_preference_for_its_own_lines() -> None:
    state = run((*goods("inv"), statement("inv")), commands=claim(FIRST))
    assert flagged(state) == []
    assert findings(state, "ORG-03") == []
    (duty,) = state.draft.duties
    assert (duty.measure_type, duty.preference) == ("142", True)


def test_a_declaration_on_one_invoice_does_not_cover_another_invoices_lines() -> None:
    facts = (*goods("inv"), statement("inv"), *goods("inv2"))
    state = run(facts, (INV, INV2), claim(FIRST, SECOND))
    assert flagged(state) == [f"lines[{SECOND}].preference"]
    by_line = {d.line_key: d.measure_type for d in state.draft.duties}
    assert by_line == {FIRST: "142", SECOND: "103"}


def test_a_declaration_on_an_invoice_with_another_origin_is_no_proof_for_the_line() -> None:
    # The proof of origin says China; the line's origin comes from it, but the invoice
    # declaration covers Turkish goods only.
    facts = (*goods("inv"), statement("inv"), obs("coo", "document.origin", "China"))
    documents = (INV, doc("coo", "certificate_of_origin"))
    state = run(facts, documents, claim(FIRST))
    assert flagged(state) == [f"lines[{FIRST}].preference"]


def test_a_eur1_for_another_origin_is_no_proof() -> None:
    # The EUR.1 says Italy (ORG-01); the user keeps the invoice's Turkey for the line.
    eur1 = (obs("eur1", "document.number", "A 1"), obs("eur1", "document.origin", "Italy"))
    turkey = set_value("o1", f"lines[{FIRST}].origin", "TR", before="IT")
    state = run((*goods("inv"), *eur1), (INV, EUR1), (*claim(FIRST), turkey))
    assert state.draft.lines[0].fields["origin"].value == "TR"
    assert flagged(state) == [f"lines[{FIRST}].preference"]
    assert state.draft.duties[0].measure_type == "103"


def test_a_eur1_covers_only_the_invoice_it_names() -> None:
    eur1 = (
        obs("eur1", "document.number", "A 1"),
        obs("eur1", "document.origin", "Turkey"),
        obs("eur1", "document.invoice_ref", "inv 118"),  # printed differently: same number
    )
    facts = (*goods("inv"), *goods("inv2"), *eur1)
    state = run(facts, (INV, INV2, EUR1), claim(FIRST, SECOND))
    assert flagged(state) == [f"lines[{SECOND}].preference"]


def test_a_eur1_naming_no_invoice_of_the_packet_covers_every_line_of_its_origin() -> None:
    eur1 = (
        obs("eur1", "document.number", "A 1"),
        obs("eur1", "document.origin", "Turkey"),
        obs("eur1", "document.invoice_ref", "X-999"),
    )
    facts = (*goods("inv"), *goods("inv2"), *eur1)
    state = run(facts, (INV, INV2, EUR1), claim(FIRST, SECOND))
    assert flagged(state) == []


def origin_declaration_condition() -> ConditionSet:
    condition = DocumentCondition(
        measure_type="410",
        description="measure 410",
        options=(ConditionOption(documents=("N864",)),),
        otherwise=("09",),
        certificates=(Certificate(code="N864", description="N864"),),
    )
    return ConditionSet(
        code=CODE, origin="TR", reference_date="2026-10-15", source="test", conditions=(condition,)
    )


def test_a_declaration_meets_a_taric_condition_only_for_its_own_invoices_lines() -> None:
    facts = (*goods("inv"), statement("inv"), *goods("inv2"))
    state = run(facts, (INV, INV2), sets=(origin_declaration_condition(),))
    met = {r.line_key: [d.code for d in r.met_by] for r in state.draft.document_requirements}
    assert met == {FIRST: ["N864"], SECOND: []}


def test_an_origin_text_that_is_no_declaration_meets_no_taric_condition() -> None:
    facts = (*goods("inv"), statement("inv", "Made in Turkey"))
    state = run(facts, sets=(origin_declaration_condition(),))
    (requirement,) = state.draft.document_requirements
    assert requirement.met_by == ()


def test_the_declaration_wordings_are_data_in_several_languages() -> None:
    rules = load_origin_proof_rules()
    for text in (
        "The exporter of the products covered by this",
        "Der Ausführer der Waren, auf die sich dieses Handelspapier bezieht",
        "L'exportateur des produits couverts par le présent document",
        "Bu belge kapsam{0}ndaki ürünlerin ihracatç{0}s{0}".format(chr(0x131)),  # dotless i
        "STATEMENT ON ORIGIN",
        "Approved exporter No. DE/123/HZA",
        "Износителят на продуктите, обхванати от този документ",
    ):
        assert is_invoice_declaration(text, rules), text
    for text in (
        "Country of origin: China",
        "WE HEREBY CERTIFY THIS INVOICE TO BE TRUE AND CORRECT.",
        "Goods of Turkish origin",
        "Prexporter",
    ):
        assert not is_invoice_declaration(text, rules), text
